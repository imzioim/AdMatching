"""Fake 주입 빌드·파이프라인 스모크 — 차원 도구 6개 + brand-safety 서브에이전트.

목적: 실제 오케스트레이션 LLM·네트워크 없이, `adapters/mocks.py`의 Fake 더블
(InMemory repo / FakeLLM / FakeSearch)만 주입해 (1) 도구·서브에이전트가 조립되고,
(2) 전체 차원 파이프라인이 끝까지 돌아 유효한 RecommendationResult가 나오는지 확인한다.
Fake 주입 seam(포트 경계)이 실제로 물려 돌아가는지 검증하는 게 핵심.

주의: rank_and_shortlist 등은 VFS(StateBackend)를 쓰는데 이는 그래프 밖에서
RuntimeError를 낸다 → 두 모듈(dimension_tools, brand_safety_subagent)의
_read_json/_write_json을 같은 in-memory dict로 monkeypatch해 단독 구동한다.
brand_safety_subagent가 그 둘을 자기 모듈로 import하므로 양쪽 다 갈아끼워야 한다.

한계: 메인 오케스트레이터(LLM이 도구 호출 순서 결정)는 Fake로 대체 불가라 여기서
다루지 않는다 — 도구를 결정론적 순서로 직접 호출해 파이프라인 로직만 검증한다.
"""

from typing import Any

import pytest

from adapters.outbound.agent.recommendation.agent import dimension_tools
from adapters.outbound.agent.recommendation.agent import brand_safety_subagent
from adapters.outbound.agent.recommendation.agent.dimension_tools import (
    build_recommendation_tools,
)
from adapters.outbound.agent.recommendation.agent.brand_safety_subagent import (
    build_brand_safety_subagent,
)
from adapters.outbound.agent.recommendation.adapters.mocks import (
    InMemoryRecommendationRepository,
    FakeLLMAnalysisClient,
    FakeWebSearchClient,
)

_TOOL_NAMES = [
    "build_candidate_pool",
    "evaluate_quantitative",
    "evaluate_budget_fit",
    "check_hard_exclusions",
    "evaluate_brand_fit",
    "rank_and_shortlist",
]


def _brief(**overrides) -> dict:
    """더미 13명(뷰티 다수)에 맞춘 유효 CampaignInput. budget은 소액→단일 top3 모드."""
    brief = {
        "ad_concept": "가을 신상 스킨케어 런칭",
        "product": "수분 크림 뷰티 스킨케어",
        "brand": "그린코스메틱",
        "budget": "100만~300만원",
        "ad_goal": "많은 사람에게 브랜드를 알리고 싶어요",
        "priority_factors": ["참여율 (Engagement Rate)", "인플루언서 이미지/평판"],
        "content_format": ["feed"],
        "post_duration": "1개월",
        "brand_tone": "진솔하고 따뜻한",
        "exclude_types": [],
    }
    brief.update(overrides)
    return brief


@pytest.fixture
def vfs(monkeypatch) -> dict[str, Any]:
    """dimension_tools·brand_safety_subagent의 VFS 입출력을 같은 in-memory dict로 대체.

    brand_safety_subagent가 _read_json/_write_json을 자기 모듈로 import하므로
    (name binding이 분리됨) 두 모듈 모두 패치해야 같은 파일 창고를 공유한다.
    """
    files: dict[str, Any] = {}
    read = lambda p, default=None: files.get(p, default)  # noqa: E731
    write = lambda p, data: files.__setitem__(p, data)  # noqa: E731
    for mod in (dimension_tools, brand_safety_subagent):
        monkeypatch.setattr(mod, "_read_json", read)
        monkeypatch.setattr(mod, "_write_json", write)
    return files


def _run_full_pipeline(vfs: dict[str, Any], brief: dict) -> dict[str, str]:
    """Fake 더블을 주입해 차원 도구 6개 + brand-safety를 결정론적 순서로 실행한다.

    반환: 도구 이름 → 요약 문자열(각 도구가 LLM에 돌려주는 한 줄). 실패 신호("후보풀이
    비어…")가 섞였는지 호출측이 확인할 수 있게 그대로 담는다.
    """
    repo = InMemoryRecommendationRepository()  # 더미 13명
    llm = FakeLLMAnalysisClient()
    search = FakeWebSearchClient()

    tools = {t.name: t for t in build_recommendation_tools(repo, brief, llm)}
    safety_tool = build_brand_safety_subagent(repo, brief, llm, search)["tools"][0]

    summaries: dict[str, str] = {}
    # build_candidate_pool 최초 → 나머지 평가(순서 무관) → brand-safety → rank 최후
    for name in ("build_candidate_pool", "evaluate_quantitative", "evaluate_budget_fit",
                 "check_hard_exclusions", "evaluate_brand_fit"):
        summaries[name] = tools[name].invoke({})
    summaries["evaluate_brand_safety"] = safety_tool.invoke({})
    summaries["rank_and_shortlist"] = tools["rank_and_shortlist"].invoke({})
    return summaries


class TestBuildSmoke:
    """조립(assembly)만 — Fake 더블이 포트를 만족해 도구·서브에이전트가 만들어지는지."""

    def test_추천_도구_6개가_이름대로_빌드된다(self):
        repo = InMemoryRecommendationRepository()
        tools = build_recommendation_tools(repo, _brief(), FakeLLMAnalysisClient())
        assert [t.name for t in tools] == _TOOL_NAMES

    def test_brand_safety_서브에이전트가_규격대로_빌드된다(self):
        sub = build_brand_safety_subagent(
            InMemoryRecommendationRepository(), _brief(),
            FakeLLMAnalysisClient(), FakeWebSearchClient(),
        )
        assert sub["name"] == "brand-safety"
        assert [t.name for t in sub["tools"]] == ["evaluate_brand_safety"]
        assert isinstance(sub["system_prompt"], str) and sub["system_prompt"].strip()
        assert sub["middleware"]  # ProgressEmitterMiddleware 부착


class TestPipelineSmoke:
    """Fake 주입으로 전체 파이프라인을 끝까지 돌려 유효 결과가 나오는지."""

    def test_전체_파이프라인이_끝까지_돌아_유효_결과를_만든다(self, vfs):
        summaries = _run_full_pipeline(vfs, _brief())

        # 어떤 도구도 '후보풀 비어있음' 실패 신호를 내지 않았다(순서·주입 정상)
        assert not any("비어 있습니다" in s for s in summaries.values())

        result = vfs["/recommendation.json"]
        assert set(result) == {"recommendations", "waitlist", "meta"}
        assert set(result["waitlist"]) == {"tier1", "tier2"}
        breakdown = result["meta"]["removed_breakdown"]
        assert set(breakdown) == {"activity_filtered", "budget_cut", "hard_excluded", "safety_removed", "final_unselected"}
        assert result["meta"]["total_candidates"] == 13  # count_all

        recs = result["recommendations"]
        assert recs, "추천이 하나 이상 나와야 한다(더미 13명에 뷰티 강후보 다수)"
        for r in recs:
            for k in ("final_score", "base_score", "brand_fit_score", "brand_safety_score"):
                assert 0.0 <= r[k] <= 1.0, f"{r['influencer_id']}.{k}={r[k]} 범위 밖"

    def test_하드제외_후보는_추천에_오르지_않는다(self, vfs):
        """평판 danger(inf_004)·선정적 콘텐츠(inf_005)는 하드필터로 랭킹에서 빠진다."""
        _run_full_pipeline(vfs, _brief())
        rec_ids = {r["influencer_id"] for r in vfs["/recommendation.json"]["recommendations"]}
        assert "inf_004" not in rec_ids  # reputation_flag=danger
        assert "inf_005" not in rec_ids  # content_flag=True

        excluded_ids = {e["influencer_id"] for e in vfs["/excluded.json"]}
        assert {"inf_004", "inf_005"} <= excluded_ids  # /excluded.json에 잡혔는지

    def test_참여율_하드제외가_파이프라인_전체를_통과해_동작한다(self, vfs):
        """단위 판정(has_low_engagement)만으론 부족하다 — 하드필터 단계까지 실제로 도달하는지.

        저ER 더미인 inf_010(매크로 600k, ER 0.30%)은 기본 브리프(소액 예산)에선
        `budget_cut`으로 먼저 빠져 하드필터에 닿지 않는다. 파이프라인 순서상 정상이지만,
        그래서 예산을 키운 브리프로 확인해야 이 경로가 열린다.
        """
        rich = dict(budget="1000만원 이상")

        _run_full_pipeline(vfs, _brief(**rich))
        assert "inf_010" not in {e["influencer_id"] for e in vfs["/excluded.json"]}, (
            "제외 유형을 고르지 않았는데 참여율로 제외되면 안 된다"
        )

        vfs.clear()
        _run_full_pipeline(vfs, _brief(**rich, exclude_types=["팔로워 수 대비 참여율이 낮은 계정"]))
        excluded = {e["influencer_id"]: e["reason"] for e in vfs["/excluded.json"]}
        assert excluded.get("inf_010") == "engagement_low"

    def test_brand_safety_점수가_rank에_반영된다(self, vfs):
        """FakeSearch(빈 결과)+FakeLLM → 평판/법규 리스크 낮음(score 0.05)이 rank까지 흘러야 한다.

        safety 파일이 안 읽히면 rank는 중립 0.5를 쓴다. 추천의 brand_safety_score가
        0.5가 아니라 0.05면, brand-safety 서브에이전트 산출물이 실제로 결합된 것.
        """
        _run_full_pipeline(vfs, _brief())
        safety = vfs["/scores_safety.json"]
        assert safety, "brand-safety가 /scores_safety.json을 써야 한다"
        recs = vfs["/recommendation.json"]["recommendations"]
        for r in recs:
            assert r["brand_safety_score"] == 0.05  # 중립 0.5가 아님 → Fake 주입 반영 확인
            # 평판/법규 모두 낮음 → 판정 '안전'
            assert safety[r["influencer_id"]]["judgment"] == "안전"


class TestBrandSafetySensitiveBranch:
    """FakeLLM.analyze_legal의 민감업종 분기가 brand-safety에 반영되는지."""

    def test_민감업종_제품은_법규리스크가_오른다(self, vfs):
        # 비민감 제품 대비 legal_risk_score가 상승(_is_sensitive_product 키워드 감지)
        _run_full_pipeline(vfs, _brief(product="다이어트 건강기능식품 체중감량"))
        safety = vfs["/scores_safety.json"]
        assert safety
        for entry in safety.values():
            assert entry["legal_risk"]["sensitive_category"] is True
            assert entry["legal_risk"]["legal_risk_score"] == 0.3  # 비민감이면 0.05
