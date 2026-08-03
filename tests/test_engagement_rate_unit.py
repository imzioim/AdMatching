"""참여율 단위(퍼센트 vs 비율) 경계 고정.

코드베이스에 두 형식이 공존한다 — InfluencerProfile·mock은 **퍼센트**(3.76 == 3.76%),
수집 파이프라인(`import_collected_ad_data.calc_engagement_rate`)과 Neo4j는 **비율**(0.0376).
둘 다 그럴듯한 float라 잘못 넣어도 크래시가 없다.

순위 산출에는 min-max 정규화라 영향이 없지만, **절대 임계값 비교**(예: '참여율이 낮은 계정'
하드 제외)에서는 판정이 통째로 뒤집힌다 — 비율 형식이 들어오면 전원이 기준 미만이 되어
후보가 전멸한다. 그래서 파이프라인 입구에서 배치로 점검하고, 그 동작을 여기서 고정한다.
"""

from typing import Any

import pytest

from adapters.outbound.agent.recommendation.agent import dimension_tools
from adapters.outbound.agent.recommendation.agent.dimension_tools import (
    build_recommendation_tools,
)
from adapters.outbound.agent.recommendation.logic.influencer_profile import (
    InfluencerProfile,
    check_engagement_rate_unit,
    ratio_to_percent,
)
from adapters.outbound.agent.recommendation.ports.repository_port import (
    RecommendationRepositoryPort,
)


def _p(iid: str, er: float, followers: int = 50_000) -> InfluencerProfile:
    return InfluencerProfile(
        influencer_id=iid, screen_name=f"@{iid}", follower_count=followers,
        category="beauty", engagement_rate=er,
    )


class TestRatioToPercent:
    @pytest.mark.parametrize(
        "ratio, expected",
        [
            (0.0376, 3.76),
            (0.021, 2.1),
            (0.068, 6.8),
            (0.0, 0.0),
        ],
    )
    def test_비율을_퍼센트로_변환한다(self, ratio, expected):
        assert ratio_to_percent(ratio) == expected

    def test_수집_파이프라인_기본값도_정상_변환된다(self):
        """calc_engagement_rate의 기본값 0.035가 3.5%로 옮겨져야 한다."""
        assert ratio_to_percent(0.035) == 3.5


class TestUnitCheck:
    """개별 값은 추측하지 않고, '표본 전원이 1% 미만'일 때만 단위 오류로 본다."""

    def test_정상_퍼센트_데이터는_통과한다(self):
        profiles = [_p(f"i{i}", er) for i, er in enumerate([3.76, 2.10, 6.80, 4.10, 2.40])]
        assert check_engagement_rate_unit(profiles) is None

    def test_전원이_1퍼센트_미만이면_단위_오류로_본다(self):
        """비율 형식(0.0376 등)이 그대로 들어온 상황."""
        profiles = [_p(f"i{i}", er) for i, er in enumerate([0.0376, 0.021, 0.068, 0.041, 0.024])]
        problem = check_engagement_rate_unit(profiles)
        assert problem is not None
        assert "ratio_to_percent" in problem  # 해결 방법을 알려줘야 한다

    def test_한_명이라도_1퍼센트_이상이면_통과한다(self):
        """진짜로 참여율이 낮은 계정들이 섞인 경우까지 오탐하면 안 된다."""
        profiles = [_p(f"i{i}", er) for i, er in enumerate([0.5, 0.3, 0.8, 0.4, 2.10])]
        assert check_engagement_rate_unit(profiles) is None

    def test_표본이_적으면_판정하지_않는다(self):
        """4명이 전부 1% 미만인 건 우연히 성립할 수 있다 — 오탐보다 미탐이 낫다."""
        profiles = [_p(f"i{i}", er) for i, er in enumerate([0.03, 0.02, 0.06, 0.04])]
        assert check_engagement_rate_unit(profiles) is None

    def test_참여율이_0인_프로필은_표본에서_제외된다(self):
        """미수집(0.0)이 섞였다고 단위 오류로 오인하면 안 된다."""
        profiles = [_p(f"z{i}", 0.0) for i in range(10)] + [_p("ok", 3.5)]
        assert check_engagement_rate_unit(profiles) is None


class _RatioRepo(RecommendationRepositoryPort):
    """비율 형식을 그대로 돌려주는(=변환을 잊은) 어댑터 흉내."""

    def __init__(self) -> None:
        self._profiles = [_p(f"i{i}", er) for i, er in enumerate([0.0376, 0.021, 0.068, 0.041, 0.024])]

    def get_all_influencers(self) -> list[InfluencerProfile]:
        return list(self._profiles)

    def get_by_ids(self, influencer_ids: list[str]) -> list[InfluencerProfile]:
        return [p for p in self._profiles if p.influencer_id in influencer_ids]

    def count_all(self) -> int:
        return len(self._profiles)


def test_파이프라인_입구에서_단위_오류를_잡아_알린다(monkeypatch):
    """build_candidate_pool은 프로필이 들어오는 유일한 지점 — 여기서 걸러야 조용한 오작동을 막는다."""
    files: dict[str, Any] = {}
    monkeypatch.setattr(dimension_tools, "_read_json", lambda p, default=None: files.get(p, default))
    monkeypatch.setattr(dimension_tools, "_write_json", lambda p, data: files.__setitem__(p, data))

    brief = {"budget": "100만~300만원", "brand": "b", "product": "p",
             "ad_goal": "잘 모르겠어요", "priority_factors": [], "ad_concept": "c"}
    tools = build_recommendation_tools(_RatioRepo(), brief, llm_client=None)  # type: ignore[arg-type]
    summary = next(t for t in tools if t.name == "build_candidate_pool").invoke({})

    assert "단위 오류" in summary
    assert "/candidates.json" not in files  # 잘못된 데이터로 후보풀을 만들지 않는다
