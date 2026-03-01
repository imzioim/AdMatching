"""
DSPy 기반 인플루언서 매칭 평가

기존 evaluation 파이프라인을 DSPy 개념으로 재구성:

  기존 코드                         DSPy 개념
  ──────────────────────────────────────────────────────────────
  AGENT_SYSTEM_PROMPT (문자열)   →  Signature (선언형 입출력 명세)
  AgentService (LangGraph)       →  InfluencerMatchingModule (dspy.Module)
  TEST_CASES 리스트              →  trainset (list[dspy.Example])
  metrics.py 4개 함수            →  matching_metric (DSPy metric 함수)
  수동 프롬프트 수정              →  MIPROv2 (Optimizer)

핵심 변화:
  - LLM이 하는 일: 카테고리 추론, TOP3 선정 + 추천문 작성 (2개 Predict)
  - Python이 하는 일: DB 검색, 점수 계산 (결정론적)
  - 할루시네이션 차단: DB에서 가져온 influencer 객체를 직접 전달 (이름 문자열 X)
  - 구조화된 출력: top3_names가 list[str] 타입 — 정규식 파싱 불필요

실행:
    uv run python evaluation/dspy_eval.py              # testset(TC 11~13)으로 최종 평가
    uv run python evaluation/dspy_eval.py --optimize   # trainset(TC 1~10)으로 MIPROv2 최적화 후 testset 평가
    uv run python evaluation/dspy_eval.py --tc 1 2     # 특정 TC 번호만 실행
"""
import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import dspy

from config.settings import Settings
from infrastructure.container import Container
from evaluation.test_cases import TEST_CASES, TEST_SET, TestCase
from evaluation.evidence_collector import load_csv_data, find_csv_records_for_influencer
from evaluation.metrics import (
    calculate_evidence_coverage,
    calculate_semantic_relevance,
    calculate_groundedness,
    calculate_competitor_check,
    calculate_overall_score,
)
from adapters.outbound.agent.tools.analysis_tools import calculate_match_score_raw
from adapters.outbound.agent.tools.search_tools import _normalize_category


# ── [1] DSPy Signatures ────────────────────────────────────────────────────────
#
# Signature = "이 LLM 호출이 무엇을 받고 무엇을 내놓는가"의 선언.
# 필드 이름과 desc가 자동으로 프롬프트 지시사항이 된다.

class InferCategories(dspy.Signature):
    """광고 정보를 분석하여 DB 검색에 사용할 카테고리를 추론합니다.
    반드시 한국어로 답변하세요."""

    ad_concept: str  = dspy.InputField(desc="광고 컨셉 설명")
    ad_item: str     = dspy.InputField(desc="광고 상품/서비스명")
    advertiser: str  = dspy.InputField(desc="광고주 브랜드명")
    categories: str  = dspy.OutputField(
        desc=(
            "쉼표로 구분된 카테고리. 반드시 다음 중에서만 선택: "
            "beauty, fashion, tech, food, travel, fitness, gaming, music, education, lifestyle"
        )
    )


class RankAndRecommend(dspy.Signature):
    """매칭 점수 결과를 분석하여 TOP3를 선정하고 한국어 추천 결과를 작성합니다.
    반드시 한국어로만 답변하세요. 중국어 사용 절대 금지."""

    ad_concept: str     = dspy.InputField(desc="광고 컨셉")
    ad_item: str        = dspy.InputField(desc="광고 아이템")
    scores_summary: str = dspy.InputField(
        desc="인플루언서별 overall_grade(S>A>B>C>D)와 차원 평가(상/중/하) JSON"
    )
    top3_names: list[str] = dspy.OutputField(
        desc="overall_grade 기준 상위 3명의 인플루언서 이름 리스트 (정확히 3개)"
    )
    recommendation: str = dspy.OutputField(
        desc=(
            "한국어 추천 결과문. 각 인플루언서별 다음 항목 포함:\n"
            "**이름**: XXX\n**종합 등급**: X\n**추천 이유**: ..."
        )
    )


# ── [2] DSPy Module ────────────────────────────────────────────────────────────
#
# Module = LLM 호출(Predict)과 결정론적 Python 로직의 결합.
# forward()의 흐름이 코드로 고정되므로 ReAct처럼 LLM이 흐름을 결정하지 않는다.
# → 할루시네이션이 발생할 수 있는 "이름 문자열 전달" 단계가 구조적으로 제거된다.

class InfluencerMatchingModule(dspy.Module):
    """
    인플루언서 매칭 DSPy 프로그램

    LLM 담당 (Predict):
      Step 1 — InferCategories : 광고 → 카테고리 추론
      Step 4 — RankAndRecommend: 점수 결과 → TOP3 선정 + 추천문

    Python 담당 (결정론적):
      Step 2 — DB 검색        : repo.find_by_categories()
      Step 3 — 점수 계산      : calculate_match_score_raw()
    """

    def __init__(self, repo):
        super().__init__()
        self.repo = repo
        self.infer_categories = dspy.Predict(InferCategories)
        self.rank             = dspy.ChainOfThought(RankAndRecommend)

    def forward(self, ad_concept: str, ad_item: str, advertiser: str):
        # ── Step 1: LLM → 카테고리 추론 ──────────────────────────────────
        cats_pred = self.infer_categories(
            ad_concept=ad_concept,
            ad_item=ad_item,
            advertiser=advertiser,
        )
        categories = [
            _normalize_category(c.strip())
            for c in cats_pred.categories.split(",")
            if c.strip()
        ]

        # ── Step 2: Python → DB 검색 (결정론적) ───────────────────────────
        influencers = self.repo.find_by_categories(categories)
        if not influencers:
            influencers = self.repo.find_all()[:10]  # fallback

        # ── Step 3: Python → 점수 계산 (결정론적) ─────────────────────────
        # calculate_match_score_raw()가 Influencer 객체를 직접 받으므로
        # 이름을 LLM에 전달했다가 다시 받는 "이름 할루시네이션" 경로가 없다.
        grade_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
        scores = []
        for inf in influencers:
            result = calculate_match_score_raw(inf, categories, [])
            scores.append({
                "name":           inf.name,
                "overall_grade":  result["overall_grade"],
                "category_fit":   result["evaluation"]["category_fit"]["grade"],
                "follower_power": result["evaluation"]["follower_power"]["grade"],
                "engagement":     result["evaluation"]["engagement"]["grade"],
                "platform_fit":   result["evaluation"]["platform_fit"]["grade"],
                "total_followers": result["raw_data"]["total_followers"],
                "engagement_rate": result["raw_data"]["engagement_rate"],
            })

        scores.sort(key=lambda x: grade_order.get(x["overall_grade"], 0), reverse=True)

        # ── Step 4: LLM → TOP3 선정 + 추천문 생성 ────────────────────────
        scores_summary = json.dumps(scores[:10], ensure_ascii=False, indent=2)
        rank_pred = self.rank(
            ad_concept=ad_concept,
            ad_item=ad_item,
            scores_summary=scores_summary,
        )

        # top3_names 보정: 점수 기준 정렬된 상위 3명으로 보정 (LLM 오류 방어)
        db_top3 = [s["name"] for s in scores[:3]]
        llm_top3 = rank_pred.top3_names if isinstance(rank_pred.top3_names, list) else []
        # LLM이 점수 기준 TOP3 안에 없는 이름을 포함하면 DB 기준으로 대체
        valid_names = {s["name"] for s in scores}
        final_top3 = [n for n in llm_top3 if n in valid_names][:3]
        if len(final_top3) < 3:
            for name in db_top3:
                if name not in final_top3:
                    final_top3.append(name)
                if len(final_top3) == 3:
                    break

        rank_pred.top3_names = final_top3
        return rank_pred


# ── [3] Metric 함수 ────────────────────────────────────────────────────────────
#
# Metric = "이 예측이 얼마나 좋은가"를 0.0~1.0으로 반환하는 함수.
# 기존 metrics.py 4개 함수를 그대로 재활용한다.
# Optimizer가 이 점수를 최대화하는 방향으로 프롬프트를 자동 조정한다.

def make_matching_metric(repo):
    """DSPy metric 함수를 클로저로 생성 (repo 주입)."""
    csv_data       = load_csv_data()
    all_influencers = repo.find_all()

    def matching_metric(example, prediction, trace=None) -> float:
        """
        4개 메트릭 PASS 비율을 반환 (0.0 ~ 1.0).

        - Evidence Coverage  ≥ 60%
        - Semantic Relevance avg ≥ 0.2
        - Groundedness       ≥ 66%
        - Competitor Check   HIGH 0명
        """
        try:
            recommended_names = list(prediction.top3_names or [])
        except AttributeError:
            return 0.0

        if not recommended_names:
            return 0.0

        # dspy.Example → TestCase 재구성 (기존 metric 함수 재사용을 위해)
        tc = TestCase(
            id=0,
            name="",
            ad_concept=example.ad_concept,
            ad_item=example.ad_item,
            advertiser=example.advertiser,
            expected_categories=list(example.expected_categories),
            competitor_brands=list(example.competitor_brands),
        )

        # evidence 수집
        evidences = []
        for name in recommended_names[:3]:
            influencer = next(
                (inf for inf in all_influencers
                 if inf.name == name or name in inf.name or inf.name in name),
                None,
            )
            db_data = None
            if influencer:
                db_data = {
                    "categories":     influencer.category_names,
                    "total_followers": influencer.total_followers,
                    "engagement_rate": influencer.engagement_rate,
                    "platforms":      {str(k): v for k, v in influencer.platform_dict.items()},
                    "description":    influencer.description,
                }
            evidences.append({
                "name":        name,
                "found_in_db": influencer is not None,
                "db_data":     db_data,
                "csv_records": find_csv_records_for_influencer(influencer, csv_data),
            })

        evidence_pack = {
            "test_case":          tc,
            "recommended_names":  recommended_names,
            "final_answer":       getattr(prediction, "recommendation", ""),
            "evidences":          evidences,
        }

        # 기존 4개 메트릭 함수 그대로 사용
        results = [
            calculate_evidence_coverage(evidence_pack),
            calculate_semantic_relevance(evidence_pack),
            calculate_groundedness(evidence_pack),
            calculate_competitor_check(evidence_pack),
        ]
        passed = sum(r["passed"] for r in results)
        return passed / len(results)

    return matching_metric


# ── [4] 결과 출력 ──────────────────────────────────────────────────────────────

def _build_evidence_pack(example, prediction, all_influencers, csv_data):
    """예측 결과로부터 evidence_pack을 구성합니다."""
    recommended_names = list(getattr(prediction, "top3_names", []) or [])
    tc = TestCase(
        id=0, name="",
        ad_concept=example.ad_concept,
        ad_item=example.ad_item,
        advertiser=example.advertiser,
        expected_categories=list(example.expected_categories),
        competitor_brands=list(example.competitor_brands),
    )
    evidences = []
    for name in recommended_names[:3]:
        influencer = next(
            (inf for inf in all_influencers
             if inf.name == name or name in inf.name or inf.name in name),
            None,
        )
        db_data = None
        if influencer:
            db_data = {
                "categories":      influencer.category_names,
                "total_followers": influencer.total_followers,
                "engagement_rate": influencer.engagement_rate,
                "platforms":       {str(k): v for k, v in influencer.platform_dict.items()},
                "description":     influencer.description,
            }
        evidences.append({
            "name":        name,
            "found_in_db": influencer is not None,
            "db_data":     db_data,
            "csv_records": find_csv_records_for_influencer(influencer, csv_data),
        })
    return {
        "test_case":         tc,
        "recommended_names": recommended_names,
        "final_answer":      getattr(prediction, "recommendation", ""),
        "evidences":         evidences,
    }


def _print_verbose_metrics(evidence_pack):
    """4개 메트릭 상세 결과를 출력합니다."""
    ec = calculate_evidence_coverage(evidence_pack)
    sr = calculate_semantic_relevance(evidence_pack)
    gr = calculate_groundedness(evidence_pack)
    cc = calculate_competitor_check(evidence_pack)
    ov = calculate_overall_score([ec, sr, gr, cc])

    def _pass(m): return "✅ PASS" if m["passed"] else "❌ FAIL"

    # ── [1] Evidence Coverage ─────────────────────────────────────────────
    print(f"\n  [1] Evidence Coverage  →  {ec['overall_score']}%  {_pass(ec)}  (임계값 {ec['threshold']}%)")
    for p in ec["per_influencer"]:
        if not p["found_in_db"]:
            print(f"      ✗ {p['name']}  DB 미존재")
            continue
        flags = "  ".join(
            f"{'✓' if v else '✗'}{k.replace('has_','').replace('_fit','fit')}"
            for k, v in p["checks"].items()
        )
        print(f"      • {p['name']:<20}  {p['coverage_score']:5.1f}%  [{flags}]")

    # ── [2] Semantic Relevance ────────────────────────────────────────────
    print(f"\n  [2] Semantic Relevance  →  평균 {sr['average_score']:.3f}  {_pass(sr)}  (임계값 {sr['threshold']})")
    for p in sr["per_influencer"]:
        kws = ", ".join(p["matched_keywords"][:5]) if p["matched_keywords"] else "없음"
        print(f"      • {p['name']:<20}  유사도 {p['similarity_score']:.3f}  매칭 키워드: [{kws}]")

    # ── [3] Groundedness ──────────────────────────────────────────────────
    print(f"\n  [3] Groundedness  →  {gr['overall_score']}%  {_pass(gr)}  (임계값 {gr['threshold']}%)")
    for p in gr["per_influencer"]:
        flags = "  ".join(f"{'✓' if v else '✗'}{k}" for k, v in p["checks"].items())
        print(f"      • {p['name']:<20}  {p['groundedness_score']:5.1f}%  [{flags}]")

    # ── [4] Competitor Check ──────────────────────────────────────────────
    print(f"\n  [4] Competitor Check  →  {_pass(cc)}  ({cc['summary']})")
    risk_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}
    for p in cc["per_influencer"]:
        print(f"      {risk_icon.get(p['risk_level'], '⚪')} {p['name']:<20}  리스크: {p['risk_level']}")
        for ca in p["competitor_ads"]:
            print(f"          └ 경쟁사 광고: {ca['brand']} / {ca['product']}")
        for sa in p["same_category_ads"][:2]:
            print(f"          └ 동일 카테고리: {sa['advertiser']} / {sa['product']}")

    # ── 종합 ──────────────────────────────────────────────────────────────
    print(f"\n  {'━'*54}")
    print(f"  종합: {ov['passed_count']}/{ov['total_count']} 통과  →  {ov['overall_percentage']}%  [Grade {ov['grade']}]  {ov['verdict']}")
    print(f"  {'━'*54}")


def _print_result(example, prediction, metric_score: float, idx: int,
                  verbose: bool = False, all_influencers=None, csv_data=None):
    tc_name = getattr(example, "tc_name", f"TC{idx}")
    print(f"\n{'─'*60}")
    print(f"[{tc_name}]  {example.ad_item} / {example.advertiser}")
    print(f"{'─'*60}")
    print(f"  추천 TOP3   : {prediction.top3_names}")
    print(f"  메트릭 점수 : {metric_score:.2f}  ({metric_score*4:.0f}/4 통과)")
    print(f"\n  [추천 결과 미리보기]")
    rec = getattr(prediction, "recommendation", "")
    for line in rec.split("\n")[:15]:
        print(f"    {line}")

    if verbose and all_influencers is not None and csv_data is not None:
        print(f"\n  [상세 메트릭]")
        ep = _build_evidence_pack(example, prediction, all_influencers, csv_data)
        _print_verbose_metrics(ep)


# ── [5] 메인 실행 ──────────────────────────────────────────────────────────────

def run_dspy_eval(tc_ids: list[int] | None = None, optimize: bool = False, verbose: bool = False, inspect: bool = False):
    # ── 컨테이너 / 설정 초기화 ────────────────────────────────────────────
    settings  = Settings()
    container = Container.get_instance()
    repo      = container.influencer_repository()
    print(f"\nDB 인플루언서 수: {repo.count()}명")

    # ── DSPy LM 설정 ──────────────────────────────────────────────────────
    # DSPy는 LiteLLM을 통해 Ollama/OpenAI/Anthropic 모두 지원한다.
    if settings.llm_provider == "ollama":
        lm = dspy.LM(
            f"ollama_chat/{settings.llm_model}",
            api_base=settings.ollama_base_url,
        )
    elif settings.llm_provider == "openai":
        lm = dspy.LM(
            f"openai/{settings.llm_model}",
            api_key=settings.openai_api_key,
        )
    elif settings.llm_provider == "anthropic":
        lm = dspy.LM(
            f"anthropic/{settings.llm_model}",
            api_key=settings.anthropic_api_key,
        )
    else:
        raise ValueError(f"지원하지 않는 provider: {settings.llm_provider}")

    dspy.configure(lm=lm)
    print(f"DSPy LM: {settings.llm_provider} / {settings.llm_model}")

    # ── trainset / testset 구성 ────────────────────────────────────────────
    # TEST_CASES (10개): MIPROv2 최적화에 사용하는 trainset
    # TEST_SET   ( 3개): 최적화 완료 후 최종 성능 검증에만 사용하는 held-out testset
    def _make_example(tc: TestCase) -> dspy.Example:
        return dspy.Example(
            tc_name=tc.name,
            ad_concept=tc.ad_concept,
            ad_item=tc.ad_item,
            advertiser=tc.advertiser,
            expected_categories=tc.expected_categories,
            competitor_brands=tc.competitor_brands,
        ).with_inputs("ad_concept", "ad_item", "advertiser")

    all_examples = [_make_example(tc) for tc in TEST_CASES]   # 최적화용
    testset      = [_make_example(tc) for tc in TEST_SET]      # 검증용

    all_tcs = TEST_CASES + TEST_SET
    if tc_ids:
        targets = [_make_example(tc) for tc in all_tcs if tc.id in tc_ids]
    else:
        targets = testset   # 기본: held-out testset으로 평가

    print(f"trainset: {len(all_examples)}개 (TC {[tc.id for tc in TEST_CASES]})  |  "
          f"testset: {len(testset)}개 (TC {[tc.id for tc in TEST_SET]})")

    # ── Module + Metric 생성 ───────────────────────────────────────────────
    module = InfluencerMatchingModule(repo)
    metric = make_matching_metric(repo)

    # ── [선택] Optimizer 실행 ─────────────────────────────────────────────
    if optimize:
        print("\n⚙️  MIPROv2 최적화 실행 중...")
        print("   (few-shot 예시 + 프롬프트 instruction 텍스트를 동시에 자동 개선합니다)")
        from dspy.teleprompt import MIPROv2
        optimizer = MIPROv2(
            metric=metric,
            auto="light",           # light / medium / heavy (탐색 예산)
            num_threads=1,          # 로컬 Ollama: 병렬 1개 (API 사용 시 늘려도 됨)
            verbose=False,
        )
        module = optimizer.compile(
            module,
            trainset=all_examples,
            minibatch=False,        # 전체 trainset 사용
        )

        out_dir = Path(__file__).parent / "outputs"
        out_dir.mkdir(exist_ok=True)
        save_path = out_dir / "dspy_optimized.json"
        module.save(str(save_path))
        print(f"✅ 최적화 완료 → {save_path}")

    # ── 평가 실행 ──────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("  DSPy 인플루언서 매칭 평가")
    print(f"{'='*60}")

    all_influencers = repo.find_all()
    csv_data        = load_csv_data()

    total_scores = []
    for i, example in enumerate(targets, 1):
        pred  = module(
            ad_concept=example.ad_concept,
            ad_item=example.ad_item,
            advertiser=example.advertiser,
        )
        score = metric(example, pred)
        total_scores.append(score)
        _print_result(example, pred, score, i,
                      verbose=verbose,
                      all_influencers=all_influencers,
                      csv_data=csv_data)

    avg = sum(total_scores) / len(total_scores) if total_scores else 0.0
    print(f"\n{'='*60}")
    print(f"  평균 메트릭 점수: {avg:.2f}  ({avg*4:.1f}/4 통과)")
    print(f"{'='*60}")

    if inspect:
        print("\n[마지막 LLM 호출 프롬프트]")
        dspy.inspect_history(n=2)   # InferCategories + RankAndRecommend


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tc",       type=int, nargs="+", help="실행할 TC 번호 (예: --tc 1 2)")
    parser.add_argument("--optimize", action="store_true",  help="MIPROv2 최적화 실행")
    parser.add_argument("--verbose",  action="store_true",  help="4개 메트릭 상세 결과 출력")
    parser.add_argument("--inspect",  action="store_true",  help="마지막 LLM 호출 프롬프트 출력")
    args = parser.parse_args()
    run_dspy_eval(tc_ids=args.tc, optimize=args.optimize, verbose=args.verbose, inspect=args.inspect)
