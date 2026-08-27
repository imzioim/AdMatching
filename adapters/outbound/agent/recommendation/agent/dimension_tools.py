"""추천 에이전트 차원(dimension) tool들 — VFS 직접 read/write.

데이터 공유 = VFS 파일 (StateBackend):
    build_candidate_pool   → /candidates.json · /filter_counts.json  (전제: 후보풀)
    evaluate_quantitative  → /scores_quant.json
    evaluate_budget_fit    → /scores_budget.json
    check_hard_exclusions  → /excluded.json
    evaluate_brand_fit     → /scores_brandfit.json
    rank_and_shortlist     → /recommendation.json  (위 전부 + brand-safety 서브에이전트의 /scores_safety.json 결합)

설계 원칙
---------
- 각 tool은 무거운 계산을 직접 하고 LLM엔 "요약 한 줄"만 반환한다(벌크 데이터는 VFS).
- `StateBackend()`는 그래프 실행 중 공용 `files` 채널에 접근한다(스모크 테스트로 검증).
- 기존 로직(tool_helpers.py / scoring.py)을 그대로 재사용한다.
- repo·brief는 build_recommendation_tools(...)에서 클로저로 바인딩한다.
"""

from __future__ import annotations

import json
from typing import Any

from deepagents.backends import StateBackend
from langchain_core.tools import tool

from adapters.outbound.agent.recommendation.logic.influencer_profile import (
    check_engagement_rate_unit,
)
from adapters.outbound.agent.recommendation.ports.analysis_port import LLMAnalysisClient
from adapters.outbound.agent.recommendation.logic.tool_helpers import (
    REFERENCE_TODAY,
    SMALL_BUDGETS,
    assign_budget_groups,
    final_score,
    passes_activity,
    safe,
    target_n,
)
from adapters.outbound.agent.recommendation.ports.repository_port import RecommendationRepositoryPort
from adapters.outbound.agent.recommendation.logic import scoring
from adapters.outbound.agent.recommendation.logic.schema import CampaignInput


# ============================================================
# VFS 헬퍼 (StateBackend = 공용 files 채널)
# ============================================================
def _read_json(path: str, default: Any = None) -> Any:
    """VFS 파일을 읽어 JSON 파싱. 없으면 default 반환."""
    backend = StateBackend()
    result = backend.read(path, offset=0, limit=1_000_000)
    if result.error or result.file_data is None:
        return default
    return json.loads(result.file_data["content"])


def _write_json(path: str, data: Any) -> None:
    """data를 컴팩트 JSON으로 VFS에 저장(이미 있으면 덮어쓰기)."""
    backend = StateBackend()
    content = json.dumps(data, ensure_ascii=False)
    existing = backend.read(path)
    if existing.error or existing.file_data is None:
        backend.write(path, content)
    else:  # 재호출 대비: 기존 내용을 새 내용으로 교체
        backend.edit(path, existing.file_data["content"], content)


# ============================================================
# 차원 tool 빌더 (repo·brief 클로저 바인딩)
# ============================================================
def build_recommendation_tools(
    repo: RecommendationRepositoryPort,
    brief: CampaignInput,
    llm_client: LLMAnalysisClient,
) -> list:
    """repo·brief·llm_client를 클로저로 묶은 차원 tool 목록을 만든다."""

    # [필수 최초] 활동·예산 1차 필터 + 적합도 점수로 후보 풀 생성 → /candidates.json
    @tool
    def build_candidate_pool() -> str:
        """[전제 단계] 후보 인플루언서 풀을 만들어 /candidates.json에 저장한다.

        활동 점검(비공개·비활동·최근 90일 미게시 제외) → 예산 1차 컷(budget_outlier 제거)
        → 캠페인 적합도 기반 점수 산출 → 상위 N명(예산 300만 미만 30 / 그 외 100) 추출.
        다른 평가 도구를 호출하기 전에 반드시 가장 먼저 실행해야 한다.
        """
        all_profiles = repo.get_all_influencers()
        total = repo.count_all()

        # 리포지토리 데이터가 파이프라인에 들어오는 유일한 지점 — 참여율 단위를 여기서 못 박는다.
        # (비율 0.0376이 퍼센트 자리에 들어오면 절대 임계값 비교가 통째로 뒤집힌다)
        unit_problem = check_engagement_rate_unit(all_profiles)
        if unit_problem:
            return unit_problem

        # 1) 계정 활동 상태 점검
        active = [p for p in all_profiles if passes_activity(p, REFERENCE_TODAY)]

        # 2) 예산 1차 컷 (budget_outlier 제거)
        pool: list[tuple] = []
        for p in active:
            bs = scoring.classify_budget_status(
                p.follower_count,
                brief["budget"],
                brief.get("content_format"),
                brief.get("post_duration"),
            )
            if bs != "budget_outlier":
                pool.append((p, bs))

        # 3) 적합도 점수 + 내림차순 정렬 → 4) 상위 N명
        candidates = scoring.compute_base_scores(pool, brief)
        candidates.sort(key=lambda c: c["base_score"], reverse=True)
        top = candidates[: target_n(brief["budget"])]

        _write_json("/candidates.json", top)
        # rank의 removed_breakdown 집계용 (활동/예산 단계 제거 수)
        _write_json("/filter_counts.json", {
            "total_db": total,
            "passed_activity": len(active),
            "passed_budget": len(pool),
            "extracted_n": len(top),
        })
        return (
            f"후보풀 생성 완료 → /candidates.json ({len(top)}명). "
            f"전체 {total} → 활동통과 {len(active)} → 예산통과 {len(pool)} → 상위 {len(top)} 추출."
        )

    # [정량] 참여율·광고비율·광고피로도·성과안정성 + 경고 플래그 계산 → /scores_quant.json
    @tool
    def evaluate_quantitative() -> str:
        """[정량 평가] 후보들의 정량 지표(참여율·광고비율·광고피로도·성과안정성)와
        경고 플래그를 계산해 /scores_quant.json에 저장한다.

        /candidates.json이 먼저 존재해야 한다(후보별 influencer_id 기준).
        후보를 제거하지 않으며, 점수/경고만 부여한다.
        """
        # 1) 후보풀 로드 (전제: build_candidate_pool 선행)
        pool = _read_json("/candidates.json", default=[])
        if not pool:
            return "후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."

        # 2) 후보 id로 프로필 일괄 조회
        ids = [c["influencer_id"] for c in pool]
        profiles = {p.influencer_id: p for p in repo.get_by_ids(ids)}
        content_format = brief.get("content_format")

        # 3) 후보별 정량 지표 + 경고 플래그 계산 (후보 제거는 하지 않음)
        scores: dict = {}
        for c in pool:
            p = profiles.get(c["influencer_id"])
            if p is None:
                continue
            metrics = scoring.compute_quantitative_metrics(p)              # 참여율·광고비율·피로도·안정성
            warnings = scoring.detect_warnings(p, metrics, content_format)  # 임계값 초과 항목 경고
            scores[c["influencer_id"]] = {
                "metrics": metrics,
                "warnings": warnings,
                "warning_count": len(warnings),
            }

        # 4) VFS 저장 + 요약 한 줄 반환 (벌크 데이터는 파일로만)
        _write_json("/scores_quant.json", scores)
        total_warn = sum(s["warning_count"] for s in scores.values())
        return f"정량 평가 완료 → /scores_quant.json ({len(scores)}명, 경고 총 {total_warn}건)"

    # [예산] 후보별 추정 단가·예산 적합 상태(적합/협의가능/초과) 계산 → /scores_budget.json
    @tool
    def evaluate_budget_fit() -> str:
        """[예산 적합도] 후보별 추정 단가와 예산 적합 상태(budget_fit / 협의가능 / 초과)를
        계산해 /scores_budget.json에 저장한다.

        /candidates.json이 먼저 존재해야 한다. 후보를 제거하지 않으며 예산 정보만 부여한다.
        """
        # 1) 후보풀 로드 (전제: build_candidate_pool 선행)
        pool = _read_json("/candidates.json", default=[])
        if not pool:
            return "후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."

        # 2) 프로필 조회 + 단가/예산 계산에 필요한 캠페인 조건 준비
        ids = [c["influencer_id"] for c in pool]
        profiles = {p.influencer_id: p for p in repo.get_by_ids(ids)}
        content_format = brief.get("content_format")
        post_duration = brief.get("post_duration")
        max_won = scoring.budget_max_won(brief["budget"])  # 예산 상한(원), 미정이면 None

        # 3) 후보별 추정 단가 → 협상 가능 여부 판정 → 예산 적합 정보 구성
        scores: dict = {}
        fit_count = 0
        for c in pool:
            p = profiles.get(c["influencer_id"])
            if p is None:
                continue
            est = scoring.estimate_cost(p, content_format, post_duration)
            # 예산 초과지만 최대예산×1.2 이내면 '협상 가능' 후보로 표시(즉시 탈락 아님)
            negotiation_flag = bool(
                max_won is not None
                and est.final_cost > max_won
                and est.final_cost <= max_won * scoring.NEGOTIABLE_RATIO
            )
            scores[c["influencer_id"]] = scoring.build_estimated_cost(
                p, content_format, post_duration,
                c["budget_status"], negotiation_flag, max_won,
            )
            if scores[c["influencer_id"]]["budget_fit"]["status"] == "budget_fit":
                fit_count += 1  # 예산 딱 맞는 후보 집계(요약용)

        # 4) VFS 저장 + 요약 (budget_fit 인원 포함)
        _write_json("/scores_budget.json", scores)
        return f"예산 적합도 평가 완료 → /scores_budget.json ({len(scores)}명, budget_fit {fit_count}명)"

    # [하드필터] 결격 후보(선정적·평판 danger·경쟁사 이력) 표시 → /excluded.json (점수 아님)
    @tool
    def check_hard_exclusions() -> str:
        """[하드 필터] 결격 후보를 가려내 /excluded.json에 저장한다.

        제거 사유: ① 콘텐츠 플래그(선정적/자극적), ② 평판 danger(심각한 논란) — 이 둘은
        브랜드 세이프티 기본값이라 광고주 선택과 무관하게 항상 적용.
        ③ 경쟁사 광고 이력, ④ 광고 게시물 비율 높음(기준 40% 이상),
        ⑤ 팔로워 대비 참여율 낮음(구간별 하한 미만) — 이 셋은 brief의 exclude_types에
        해당 항목이 있을 때만 적용.
        /candidates.json이 먼저 존재해야 한다. 점수가 아니라 '제외 대상'만 표시한다.
        """
        # 1) 후보풀 로드 (전제: build_candidate_pool 선행)
        pool = _read_json("/candidates.json", default=[])
        if not pool:
            return "후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."

        # 2) 프로필 조회 + 광고주가 고른 exclude_type에 따라 켜지는 선택형 검사들
        ids = [c["influencer_id"] for c in pool]
        profiles = {p.influencer_id: p for p in repo.get_by_ids(ids)}
        exclude = set(brief.get("exclude_types") or [])
        # 경쟁사 검사는 광고주가 유형을 고르고 + **쓸 수 있는** 이름이 하나라도 있어야 성립한다.
        # 입력이 있어도 전부 1글자면 판정에 쓰이지 않으므로(usable_competitor_targets),
        # 원본 목록이 아니라 걸러진 결과로 판단해야 한다 — 아래 요약도 이 값으로 만든다.
        competitor_brands = brief.get("competitor_brands") or []
        usable_competitors = scoring.usable_competitor_targets(competitor_brands)
        want_competitor = "최근 경쟁사 광고 이력이 있는 계정" in exclude
        check_competitor = want_competitor and bool(usable_competitors)
        check_ad_ratio = "광고 게시물 비율이 높은 계정" in exclude
        check_low_er = "팔로워 수 대비 참여율이 낮은 계정" in exclude

        # 3) 후보별 결격 사유 판정
        # elif 체인이라 **사유는 하나만** 남는다. 순서가 바꾸는 건 '누가 제외되느냐'가 아니라
        # (어느 조건에 걸리든 제외된다) '어떤 사유로 보고되느냐'다.
        #
        # 항상 적용되는 둘(콘텐츠 플래그·평판 danger)을 앞에 두는 이유: supervisor는
        # hard_excluded가 많으면 exclude_types를 1~2개 덜어내고 재호출한다(supervisor_prompts).
        # 순서가 반대라면 '선정적 콘텐츠 + 광고비율'에 둘 다 걸린 후보가 ad_ratio_high로 보고되고,
        # supervisor가 그 유형을 빼고 재시도해도 content_flag로 또 제외된다 — 헛수고다.
        # 지금 순서면 보고되는 사유가 항상 **완화해도 안 풀리는 쪽**이 된다.
        # (그룹 안의 순서 ①↔② / ③↔④↔⑤에는 근거가 없고 실질 영향도 없다.)
        excluded: list = []
        for c in pool:
            p = profiles.get(c["influencer_id"])
            if p is None:
                continue
            reason = detail = None
            if p.content_flag:
                reason, detail = "content_flag", "선정적/자극적 콘텐츠 비중이 높은 계정"
            elif p.reputation_flag == "danger":
                reason, detail = "reputation_danger", "심각한 논란 이력 확인"
            elif check_competitor and scoring.detect_competitor(p, competitor_brands):
                reason, detail = "competitor_detected", "경쟁사 협업 이력"
            elif check_ad_ratio and scoring.has_high_ad_ratio(p):
                reason, detail = "ad_ratio_high", (
                    f"광고 게시물 비율 {p.ad_post_ratio}% "
                    f"(기준 {scoring.ad_ratio_high_threshold()}% 이상)"
                )
            elif check_low_er and scoring.has_low_engagement(p):
                reason, detail = "engagement_low", (
                    f"참여율 {p.engagement_rate}% (팔로워 {p.follower_count:,}명 구간 기준 "
                    f"{scoring.min_engagement_rate_pct(p.follower_count)}% 미만)"
                )
            if reason:  # 하나라도 걸리면 제외 목록에 추가
                excluded.append({
                    "influencer_id": c["influencer_id"],
                    "screen_name": c["screen_name"],
                    "reason": reason,
                    "detail": detail,
                })

        # 4) 제외 목록 저장 + 요약 (점수가 아니라 '제외 대상'만 표시)
        _write_json("/excluded.json", excluded)
        summary = f"하드 필터 완료 → /excluded.json (제외 {len(excluded)}명 / 전체 {len(pool)}명)"
        # 유형은 골랐는데 판정할 이름이 없으면 필터가 아무 일도 하지 않는다. 조용히 넘기면
        # 광고주는 걸러졌다고 믿으므로, 사유를 요약에 남겨 상위 에이전트가 보고하게 한다.
        # '목록이 아예 없음'과 '입력은 했는데 너무 짧음'은 광고주가 할 일이 달라 문구를 나눈다.
        # 경계(map_input)가 알아듣지 못해 버린 제외 유형 — 광고주는 제외했다고 믿는데
        # 필터가 안 걸린 상태다. 조용히 넘기지 않고 무엇이 무시됐는지 그대로 보고한다.
        unknown_excludes = brief.get("unrecognized_exclude_types") or []
        if unknown_excludes:
            summary += (
                f" ※ 알 수 없는 제외 유형 {len(unknown_excludes)}개는 적용하지 못했습니다: "
                f"{', '.join(repr(t) for t in unknown_excludes)}."
            )
        if want_competitor:
            dropped = len([b for b in competitor_brands if str(b or "").strip()]) - len(usable_competitors)
            if not usable_competitors:
                why = (
                    "브랜드명이 한 글자뿐이라 판정할 수 없어"
                    if competitor_brands
                    else "경쟁사 브랜드 목록이 없어"
                )
                summary += f" ※ {why} '경쟁사 광고 이력' 필터는 건너뛰었습니다."
            elif dropped > 0:
                summary += (
                    f" ※ 한 글자 브랜드명 {dropped}개는 아무 브랜드에나 걸려 제외하고, "
                    f"{len(usable_competitors)}개로 '경쟁사 광고 이력'을 판정했습니다."
                )
        return summary

    # [브랜드적합·LLM] 톤·크리에이티브를 LLM으로 분석해 적합도 산출 → /scores_brandfit.json
    @tool
    def evaluate_brand_fit() -> str:
        """[브랜드 적합도·LLM] 후보별 톤·크리에이티브를 LLM으로 분석해 브랜드 적합도를
        평가하고 /scores_brandfit.json에 저장한다.

        /candidates.json이 먼저 존재해야 한다. 후보를 제거하지 않으며 적합도 점수·판정만
        부여한다(LLM 실패 시 중립값 0.5로 후보 유지).
        """
        # 1) 후보풀 로드 (전제: build_candidate_pool 선행)
        pool = _read_json("/candidates.json", default=[])
        if not pool:
            return "후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."

        # 2) 후보 id로 프로필 일괄 조회
        ids = [c["influencer_id"] for c in pool]
        profiles = {p.influencer_id: p for p in repo.get_by_ids(ids)}

        # 3) 후보별 톤·크리에이티브를 LLM으로 분석 → 브랜드 적합도 집계
        scores: dict = {}
        fit_count = 0
        for c in pool:
            p = profiles.get(c["influencer_id"])
            if p is None:
                continue
            # lambda p=p: None 가드(위)로 좁힌 타입을 클로저 안에서도 유지 + 루프 변수 늦은 바인딩 방지
            #   (LLM 호출 실패 시 safe()가 중립값 0.5 결과로 대체 → 후보 유지)
            tone = safe(lambda p=p: llm_client.analyze_tone(p, brief), scoring.neutral_tone_analysis())
            creative = safe(lambda p=p: llm_client.analyze_creative(p, brief), scoring.neutral_creative_analysis())
            brand_fit = scoring.aggregate_brand_fit(tone, creative)  # 톤5:크리에이티브5 → 적합/보통/부적합
            scores[c["influencer_id"]] = {
                "tone_analysis": tone,
                "creative_analysis": creative,
                "brand_fit": brand_fit,
            }
            if brand_fit["judgment"] == "적합":
                fit_count += 1

        # 4) VFS 저장 + 요약 (적합 판정 인원 포함)
        _write_json("/scores_brandfit.json", scores)
        return f"브랜드 적합도 평가 완료 → /scores_brandfit.json ({len(scores)}명, 적합 {fit_count}명)"

    # [최종·마지막] 모든 차원 점수 결합·랭킹 + waitlist·meta 생성 → /recommendation.json
    @tool
    def rank_and_shortlist() -> str:
        """[최종 결합·마지막] 모든 차원 점수를 합쳐 최종 추천을 확정해 /recommendation.json에 저장한다.

        읽기: /candidates.json · /scores_quant.json · /scores_budget.json ·
        /scores_brandfit.json · /scores_safety.json(없으면 brand_safety=0.5 중립) ·
        /excluded.json · /filter_counts.json.
        final_score = base×0.5 + brand_fit×0.3 + (1−safety)×0.2 − 경고감점.
        하드제외·brand-safety 즉시제거 후보를 빼고 랭킹 → 상위 N(예산 300만 미만 3 / 그 외 예산그룹별 9) →
        waitlist(tier1 순위밖 / tier2 제외후보) + meta(removed_breakdown).
        모든 평가 도구를 먼저 실행한 뒤 가장 마지막에 호출한다.
        """
        # 1) 후보풀·필터 카운트 로드 (전제: build_candidate_pool 선행)
        #    후보 0명(전원 필터 탈락)이어도 아래로 흘려보내 removed_breakdown을 채운다.
        #    단, filter_counts가 아예 없으면 build_candidate_pool 미실행(순서 오류)이므로
        #    그때만 조기 반환한다 — build_candidate_pool은 후보 0명이어도 이 파일을 항상 쓴다.
        pool = _read_json("/candidates.json", default=[])
        filter_counts = _read_json("/filter_counts.json", default=None)
        if not pool and filter_counts is None:
            return "후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."
        # 위 조기 반환은 '후보도 없고 + 파일도 없을 때'만 걸린다. 그래서 **후보는 있는데
        # 파일만 없는** 경우가 여기까지 흘러온다(VFS가 부분적으로만 채워진 상태).
        # 그대로 두면 아래 8)의 .get()이 None에서 죽으므로 빈 dict로 바꾼다 — 그러면 각
        # .get(키, len(pool))이 '전부 통과'로 떨어져 단계별 제거 수가 0이 된다.
        # 모르는 값을 0으로 보고할 뿐, 없는 숫자를 지어내지 않는다.
        filter_counts = filter_counts or {}

        # 2) 각 차원 점수 파일 로드 (미실행 도구는 기본값 — safety 없으면 중립 0.5로 처리)
        quant = _read_json("/scores_quant.json", default={})
        budget = _read_json("/scores_budget.json", default={})
        brandfit = _read_json("/scores_brandfit.json", default={})
        safety = _read_json("/scores_safety.json", default={})  # 없으면 {} → 중립 0.5
        excluded = _read_json("/excluded.json", default=[])

        # 3) 조회 인덱스 준비: 제외 id 집합 · id→후보 매핑 · id→프로필 매핑
        excluded_ids = {e["influencer_id"] for e in excluded}
        by_id = {c["influencer_id"]: c for c in pool}
        profiles = {p.influencer_id: p for p in repo.get_by_ids(list(by_id))}
        # brand-safety 즉시제거(critical 논란 / 민감업종+과장광고) — 점수와 무관하게 랭킹서 빼고
        # tier2(운영자 검토)로 보낸다. 하드제외와 겹치면 하드제외로만 집계(중복 제거).
        safety_removed_ids = {
            iid for iid, s in safety.items()
            if isinstance(s, dict) and s.get("immediate_removal")
            and iid in by_id and iid not in excluded_ids
        }

        # 후보 1명의 여러 차원 점수를 한 dict로 합치는 헬퍼 (누락 값은 중립 0.5)
        def _info(c: dict) -> dict:
            iid = c["influencer_id"]
            b = budget.get(iid, {})
            bfit = b.get("budget_fit", {})
            bf = brandfit.get(iid, {}).get("brand_fit", {})
            sf = safety.get(iid, {})
            q = quant.get(iid, {})
            return {
                "influencer_id": iid,
                "screen_name": c["screen_name"],
                "base_score": c["base_score"],
                "brand_fit_score": bf.get("score", 0.5),
                "brand_safety_score": sf.get("score", 0.5),  # 없으면 중립
                "budget_status": bfit.get("status", c["budget_status"]),
                "negotiation_flag": bfit.get("negotiation_flag", False),
                "warnings": [w["flag"] for w in q.get("warnings", [])],
                # ── 아래는 리포트가 '왜 이 점수인지'를 설명하는 데 쓰는 근거. 새로 계산하지 않고
                #    이미 읽어 둔 차원 파일에서 그대로 꺼낸다. 추천 레코드에만 싣는다(tier1은 제외 —
                #    최대 수십~수백 명이라 붙이면 출력이 한 자릿수 배로 커진다).
                "score_breakdown": c.get("score_breakdown"),        # 선발 점수 3분해
                "metrics": q.get("metrics"),                        # 참여율·광고피로도·성과안정성 등
                "warning_details": q.get("warnings", []),           # flag + 사람이 읽을 message
                "brand_fit_judgment": bf.get("judgment"),
                "brand_fit_summary": bf.get("summary"),
                "brand_safety_judgment": sf.get("judgment"),
                "brand_safety_summary": sf.get("summary"),
                "estimated_cost": b.get("final", {}).get("final_cost"),  # 기간 반영 최종 추정 단가(원)
            }

        # 최종 추천 레코드 1건(dict)을 조립하는 헬퍼
        def _rec(info: dict, final: float, wc: int, wd: float, rank: int, group) -> dict:
            return {
                "rank": rank, "budget_group": group,
                "influencer_id": info["influencer_id"], "screen_name": info["screen_name"],
                "final_score": final, "base_score": info["base_score"],
                "brand_fit_score": info["brand_fit_score"],
                "brand_safety_score": info["brand_safety_score"],
                "warning_count": wc, "warning_deduction": wd,
                "budget_status": info["budget_status"], "negotiation_flag": info["negotiation_flag"],
                # 판단 근거 (리포트용) — 점수만으로는 '왜'를 설명할 수 없다
                "score_breakdown": info["score_breakdown"],
                "metrics": info["metrics"],
                "warnings": info["warning_details"],
                "brand_fit_judgment": info["brand_fit_judgment"],
                "brand_fit_summary": info["brand_fit_summary"],
                "brand_safety_judgment": info["brand_safety_judgment"],
                "brand_safety_summary": info["brand_safety_summary"],
                "estimated_cost": info["estimated_cost"],
            }

        # 4) 하드제외 후보를 빼고 후보별 최종 점수 산출 → 내림차순 정렬
        enriched: list[tuple] = []
        for c in pool:
            if c["influencer_id"] in excluded_ids or c["influencer_id"] in safety_removed_ids:
                continue  # 하드 필터 + brand-safety 즉시제거 대상은 랭킹에서 제외
            info = _info(c)
            wc = len(info["warnings"])
            # final = base×0.5 + brand_fit×0.3 + (1−safety)×0.2 − 경고감점
            final, wd = final_score(
                info["base_score"], info["brand_fit_score"], info["brand_safety_score"], wc
            )
            enriched.append((info, final, wc, wd))
        enriched.sort(key=lambda x: (x[1], x[0]["base_score"]), reverse=True)  # 최종점수, 동점 시 base_score

        # 5) 추천 선발: 소액예산=단일 top3 / 그 외=예산그룹(low·mid·high)별 각 3명(총 9)
        grouped = brief["budget"] not in SMALL_BUDGETS
        recs: list = []
        selected: set = set()
        id_to_group: dict = {}

        if not grouped:
            # 단일 모드: 최종 점수 상위 3명
            for rank, (info, final, wc, wd) in enumerate(enriched[:3], 1):
                recs.append(_rec(info, final, wc, wd, rank, None))
                selected.add(info["influencer_id"])
        else:
            # 그룹 모드: 팔로워 3분위로 그룹 배정 후 그룹별 상위 3명
            groups, id_to_group = assign_budget_groups(enriched, profiles)
            chosen = {g: list(groups[g][:3]) for g in ("low", "medium", "high")}
            # 그룹별 3명이 안 차면 남은 후보(점수순)로 채워 총 9명 유지
            picked = {it[0]["influencer_id"] for g in chosen for it in chosen[g]}
            leftover = sorted(
                (it for it in enriched if it[0]["influencer_id"] not in picked),
                key=lambda x: (x[1], x[0]["base_score"]), reverse=True,
            )
            for g in ("low", "medium", "high"):
                while len(chosen[g]) < 3 and leftover:
                    chosen[g].append(leftover.pop(0))
            for g in ("low", "medium", "high"):
                for rank, (info, final, wc, wd) in enumerate(chosen[g], 1):
                    recs.append(_rec(info, final, wc, wd, rank, g))
                    selected.add(info["influencer_id"])

        # 6) waitlist tier1: 통과했으나 순위 밖 (탈락 아님)
        tier1 = [
            {
                "influencer_id": info["influencer_id"], "screen_name": info["screen_name"],
                "final_score": final,
                "budget_group": id_to_group.get(info["influencer_id"]) if grouped else None,
                "budget_status": info["budget_status"], "negotiation_flag": info["negotiation_flag"],
                "reason_not_selected": "그룹 내 순위 초과" if grouped else "최종 순위 초과",
                "warnings": info["warnings"],
            }
            for (info, final, wc, wd) in enriched
            if info["influencer_id"] not in selected
        ]

        # 7) waitlist tier2: 하드제외 + brand-safety 즉시제거 후보 (운영자 검토용)
        tier2 = [
            {
                "influencer_id": e["influencer_id"], "screen_name": e["screen_name"],
                "base_score": by_id.get(e["influencer_id"], {}).get("base_score", 0.0),
                "budget_status": by_id.get(e["influencer_id"], {}).get("budget_status", "budget_fit"),
                "removal_reason": e["reason"], "removal_detail": e["detail"],
                "operator_review_required": True, "restored": False,
            }
            for e in excluded
        ] + [
            {
                "influencer_id": iid, "screen_name": by_id[iid]["screen_name"],
                "base_score": by_id[iid]["base_score"],
                "budget_status": by_id[iid]["budget_status"],
                "removal_reason": "brand_safety",
                "removal_detail": safety[iid].get("immediate_removal_reason") or "브랜드 세이프티 즉시 제거",
                "operator_review_required": True, "restored": False,
            }
            for iid in sorted(safety_removed_ids)  # set → 정렬로 출력 결정론화
        ]

        # 8) meta + 단계별 제거 수 분해 (활동필터 / 예산컷 / 하드제외 / 세이프티 / 순위밖)
        total_db = filter_counts.get("total_db", len(pool))
        passed_activity = filter_counts.get("passed_activity", len(pool))
        passed_budget = filter_counts.get("passed_budget", len(pool))
        activity_filtered = max(0, total_db - passed_activity)
        budget_cut = max(0, passed_activity - passed_budget)
        hard_excluded = len(excluded)
        safety_removed = len(safety_removed_ids)
        final_unselected = len(tier1)
        total_removed = activity_filtered + budget_cut + hard_excluded + safety_removed + final_unselected

        result = {
            "recommendations": recs,
            "waitlist": {"tier1": tier1, "tier2": tier2},
            "meta": {
                "total_candidates": total_db,
                "total_recommended": len(recs),
                "total_removed": total_removed,
                "removed_breakdown": {
                    "activity_filtered": activity_filtered,
                    "budget_cut": budget_cut,
                    "hard_excluded": hard_excluded,
                    "safety_removed": safety_removed,
                    "final_unselected": final_unselected,
                },
            },
        }
        _write_json("/recommendation.json", result)
        return (
            f"최종 추천 확정 → /recommendation.json. 추천 {len(recs)}명 / "
            f"대기 tier1 {len(tier1)}·tier2 {len(tier2)} / 제거 {total_removed} "
            f"(활동{activity_filtered}·예산{budget_cut}·하드{hard_excluded}·세이프티{safety_removed}·순위밖{final_unselected})"
        )

    return [
        build_candidate_pool,
        evaluate_quantitative,
        evaluate_budget_fit,
        check_hard_exclusions,
        evaluate_brand_fit,
        rank_and_shortlist,
    ]
