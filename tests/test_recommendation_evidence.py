"""최종 추천 레코드에 리포트용 판단 근거가 실리는지 (이슈 #17).

배경: 리포트 Agent가 '왜 제외됐는지 / 왜 이 점수인지'를 설명하려면 근거가 필요한데,
각 차원 도구가 만든 상세는 VFS 파일에만 있고 최종 출력에는 점수만 실렸다. 새로 계산하는
것은 없고 rank_and_shortlist가 이미 읽고 있는 dict에서 더 꺼내 담는다.

범위 결정(이슈 #17): **추천 후보에만** 붙인다. tier1은 최대 수십~수백 명이라 붙이면
출력이 한 자릿수 배로 커지고, '왜 순위 밖인지'는 기존 reason_not_selected로 충분하다.
근거는 **한 줄 요약(summary)까지만** — 원본 분석(tone_analysis 등)은 supervisor LLM
컨텍스트를 통과하므로 싣지 않는다.
"""

import json
from typing import Any

import pytest

from adapters.outbound.agent.recommendation.agent import brand_safety_subagent as BS
from adapters.outbound.agent.recommendation.agent import dimension_tools as DT
from adapters.outbound.agent.recommendation.agent.brand_safety_subagent import (
    build_brand_safety_subagent,
)
from adapters.outbound.agent.recommendation.agent.dimension_tools import (
    build_recommendation_tools,
)
from adapters.outbound.agent.recommendation.adapters.mocks import (
    FakeLLMAnalysisClient,
    FakeWebSearchClient,
    InMemoryRecommendationRepository,
)

_BRIEF = {
    "ad_concept": "가을 신상 스킨케어 런칭",
    "product": "수분 크림 뷰티 스킨케어",
    "brand": "그린코스메틱",
    "budget": "100만~300만원",
    "ad_goal": "많은 사람에게 브랜드를 알리고 싶어요",
    "priority_factors": ["참여율 (Engagement Rate)"],
    "content_format": ["feed"],
    "post_duration": "1개월",
    "brand_tone": "진솔하고 따뜻한",
    "exclude_types": [],
    "competitor_brands": None,
}


@pytest.fixture
def result(monkeypatch) -> dict[str, Any]:
    """Fake 더블로 전체 파이프라인을 돌려 /recommendation.json을 돌려준다."""
    files: dict[str, Any] = {}
    for mod in (DT, BS):
        monkeypatch.setattr(mod, "_read_json", lambda p, default=None: files.get(p, default))
        monkeypatch.setattr(mod, "_write_json", lambda p, data: files.__setitem__(p, data))

    repo, llm = InMemoryRecommendationRepository(), FakeLLMAnalysisClient()
    tools = {t.name: t for t in build_recommendation_tools(repo, _BRIEF, llm)}
    safety = build_brand_safety_subagent(repo, _BRIEF, llm, FakeWebSearchClient())["tools"][0]

    for name in ("build_candidate_pool", "evaluate_quantitative", "evaluate_budget_fit",
                 "check_hard_exclusions", "evaluate_brand_fit"):
        tools[name].invoke({})
    safety.invoke({})
    tools["rank_and_shortlist"].invoke({})
    return files["/recommendation.json"]


class Test추천_근거_부착:
    def test_선발_점수_3분해가_실린다(self, result):
        """'우선 고려 요소를 얼마나 반영했나'를 설명하려면 base_score 내역이 필요하다."""
        bd = result["recommendations"][0]["score_breakdown"]
        assert set(bd) == {"product_brand_fit_score", "ad_goal_score", "priority_factor_score"}

    def test_정량_지표가_실린다(self, result):
        """원설계 리포트의 '참여율 3.76% | 광고 피로도 0.15 | 성과 안정성 0.82' 줄에 필요."""
        m = result["recommendations"][0]["metrics"]
        for k in ("engagement_rate", "ad_fatigue_index", "performance_stability", "ad_post_ratio"):
            assert k in m, f"{k} 누락"

    def test_추정_단가_금액이_실린다(self, result):
        """원설계 리포트의 '추정 단가: 52만원'. 종전엔 budget_status만 있어 금액을 쓸 수 없었다."""
        cost = result["recommendations"][0]["estimated_cost"]
        assert isinstance(cost, int) and cost > 0

    def test_브랜드핏과_세이프티의_판정과_요약이_실린다(self, result):
        """점수(0.9)만으로는 '왜 적합한지'를 문장으로 쓸 수 없다."""
        r = result["recommendations"][0]
        assert r["brand_fit_judgment"] in ("적합", "보통", "부적합")
        assert r["brand_fit_summary"]
        assert r["brand_safety_judgment"] in ("안전", "주의", "위험")
        assert r["brand_safety_summary"], "brand-safety 서브에이전트가 summary를 저장해야 한다"

    def test_경고는_flag가_아니라_설명_메시지까지_실린다(self, result):
        """'Warning: 없음' / '광고 비율이 높아요' 같은 문장을 리포트가 그대로 쓸 수 있어야 한다."""
        warned = [r for r in result["recommendations"] if r["warnings"]]
        if not warned:
            pytest.skip("이번 브리프에선 경고가 붙은 추천 후보가 없음")
        w = warned[0]["warnings"][0]
        assert "flag" in w and "message" in w


class Test범위_제한:
    """근거는 추천에만 — tier1까지 붙이면 출력이 한 자릿수 배로 커진다."""

    def test_tier1에는_무거운_근거를_붙이지_않는다(self, result):
        tier1 = result["waitlist"]["tier1"]
        assert tier1, "이 브리프에선 대기 후보가 있어야 한다"
        for item in tier1:
            for heavy in ("metrics", "score_breakdown", "brand_fit_summary", "estimated_cost"):
                assert heavy not in item, f"tier1에 {heavy}가 실렸다"

    def test_tier1은_순위밖_사유로_설명된다(self, result):
        """무거운 근거 없이도 '왜 순위 밖인지'는 설명돼야 한다."""
        item = result["waitlist"]["tier1"][0]
        assert item["reason_not_selected"]
        assert "final_score" in item

    def test_원본_분석은_싣지_않는다(self, result):
        """tone_analysis·reputation_risk 전체는 supervisor LLM 컨텍스트를 통과하므로 제외."""
        r = result["recommendations"][0]
        for heavy in ("tone_analysis", "creative_analysis", "reputation_risk", "legal_risk"):
            assert heavy not in r

    def test_최종_출력_키는_계약_3개뿐이다(self, result):
        """supervisor 프롬프트가 가리키는 키와 실제 출력이 어긋나면 조용히 빈 값이 전달된다.

        예전에는 프롬프트가 mock에만 있던 full_state를 넘기라고 지시했다(이슈 #17).
        """
        assert set(result) == {"recommendations", "waitlist", "meta"}

    def test_mock과_실제_출력의_키가_같다(self):
        """mock 모드에서만 다른 모양이 나오면 supervisor·리포트가 mock에 맞춰 잘못 만들어진다."""
        import json as _json

        from adapters.outbound.agent.recommendation.recommendation_agent_factory import (
            _empty_result,
        )
        from adapters.outbound.agent.supervisor.mock.recommendation_mock import (
            call_recommendation_agent as mock_tool,
        )

        mock_out = _json.loads(
            mock_tool.invoke({"target_categories": ["Beauty"], "preferred_platforms": ["instagram"]})
        )
        assert set(mock_out) == set(_empty_result())

    def test_출력_크기가_감당_가능한_수준을_유지한다(self, result):
        """근거를 붙여도 supervisor 컨텍스트를 위협하지 않아야 한다(회귀 감시용 상한)."""
        size = len(json.dumps(result, ensure_ascii=False))
        assert size < 30_000, f"결과가 {size}바이트 — 원본 분석이 새어 들어갔는지 확인할 것"
