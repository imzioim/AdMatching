"""check_hard_exclusions — 광고주가 고른 제외 유형이 실제로 후보를 걸러내는지.

배경: exclude_types 선택지는 9개인데, 오랫동안 광고주 선택으로 실제 제외되는 항목이
하나도 없었다(경쟁사 이력은 판정 함수 `detect_competitor`의 내용이 비어 있어 항상 False). '광고 게시물 비율이
높은 계정'을 첫 번째 선택 반영 항목으로 구현하면서, 그 동작을 여기서 고정한다.

임계값은 경고(ad_ratio_high)와 같은 `scoring._AD_RATIO_HIGH`를 쓴다 — 새 매직넘버를
만들지 않고 술어(`has_high_ad_ratio`)만 공개해 한 곳에서 관리한다.
"""

from typing import Any, Optional

import pytest

from adapters.outbound.agent.recommendation.agent import dimension_tools
from adapters.outbound.agent.recommendation.agent.dimension_tools import (
    build_recommendation_tools,
)
from adapters.outbound.agent.recommendation.logic import scoring
from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile
from adapters.outbound.agent.recommendation.ports.repository_port import (
    RecommendationRepositoryPort,
)

_AD_RATIO_TYPE = "광고 게시물 비율이 높은 계정"
_THRESHOLD = scoring.ad_ratio_high_threshold()  # 40.0


class _FakeRepo(RecommendationRepositoryPort):
    def __init__(self, profiles: list[InfluencerProfile]) -> None:
        self._by_id = {p.influencer_id: p for p in profiles}

    def get_all_influencers(self) -> list[InfluencerProfile]:
        return list(self._by_id.values())

    def get_by_ids(self, influencer_ids: list[str]) -> list[InfluencerProfile]:
        return [self._by_id[i] for i in influencer_ids if i in self._by_id]

    def count_all(self) -> int:
        return len(self._by_id)


@pytest.fixture
def vfs(monkeypatch) -> dict[str, Any]:
    """dimension_tools의 VFS 입출력을 in-memory dict로 대체 (StateBackend는 그래프 밖에서 못 쓴다)."""
    files: dict[str, Any] = {}
    monkeypatch.setattr(dimension_tools, "_read_json", lambda p, default=None: files.get(p, default))
    monkeypatch.setattr(dimension_tools, "_write_json", lambda p, data: files.__setitem__(p, data))
    return files


def _profile(iid: str, *, ad_ratio: float = 10.0, content_flag: bool = False,
             reputation: str = "clean") -> InfluencerProfile:
    return InfluencerProfile(
        influencer_id=iid, screen_name=f"@{iid}", follower_count=50_000, category="beauty",
        ad_post_ratio=ad_ratio, content_flag=content_flag, reputation_flag=reputation,  # type: ignore[arg-type]
    )


def _run(vfs: dict[str, Any], profiles: list[InfluencerProfile],
         exclude_types: Optional[list[str]] = None) -> dict[str, dict]:
    """check_hard_exclusions를 단독 실행하고 {influencer_id: 제외항목} 으로 돌려준다."""
    vfs["/candidates.json"] = [
        {"influencer_id": p.influencer_id, "screen_name": p.screen_name,
         "base_score": 0.5, "budget_status": "budget_fit"}
        for p in profiles
    ]
    brief = {"budget": "100만~300만원", "brand": "그린코스메틱", "exclude_types": exclude_types}
    tools = build_recommendation_tools(_FakeRepo(profiles), brief, llm_client=None)  # type: ignore[arg-type]
    next(t for t in tools if t.name == "check_hard_exclusions").invoke({})
    return {e["influencer_id"]: e for e in vfs["/excluded.json"]}


class Test광고비율_하드제외:
    """광고주가 '광고 게시물 비율이 높은 계정'을 고른 경우에만 임계값 이상을 제외한다."""

    def test_고르면_임계값_이상이_제외된다(self, vfs):
        excluded = _run(
            vfs,
            [_profile("heavy", ad_ratio=45.0), _profile("light", ad_ratio=10.0)],
            exclude_types=[_AD_RATIO_TYPE],
        )
        assert "heavy" in excluded
        assert "light" not in excluded
        assert excluded["heavy"]["reason"] == "ad_ratio_high"
        assert "45.0%" in excluded["heavy"]["detail"]  # 사유에 실제 수치가 드러나야 함

    def test_고르지_않으면_제외되지_않는다(self, vfs):
        """선택 기반 필터다 — 안 고른 광고주에게까지 적용하면 후보를 부당하게 줄인다."""
        excluded = _run(vfs, [_profile("heavy", ad_ratio=45.0)], exclude_types=[])
        assert excluded == {}

    def test_exclude_types가_None이어도_안전하다(self, vfs):
        assert _run(vfs, [_profile("heavy", ad_ratio=45.0)], exclude_types=None) == {}

    @pytest.mark.parametrize(
        "ratio, expected_excluded",
        [
            (_THRESHOLD - 0.1, False),  # 39.9 — 기준 미만
            (_THRESHOLD, True),         # 40.0 — 경계 포함
            (_THRESHOLD + 0.1, True),   # 40.1
        ],
    )
    def test_경계값은_기준_이상부터_제외(self, vfs, ratio, expected_excluded):
        excluded = _run(vfs, [_profile("x", ad_ratio=ratio)], exclude_types=[_AD_RATIO_TYPE])
        assert ("x" in excluded) is expected_excluded

    def test_경고와_같은_임계값을_쓴다(self):
        """경고(ad_ratio_high)와 하드 제외가 서로 다른 기준을 쓰면 설명할 수 없는 결과가 나온다."""
        assert scoring.has_high_ad_ratio(_profile("a", ad_ratio=_THRESHOLD)) is True
        assert scoring.has_high_ad_ratio(_profile("b", ad_ratio=_THRESHOLD - 0.1)) is False


class Test기본_안전필터와의_관계:
    """선정적·평판 danger는 광고주 선택과 무관하게 항상 적용된다(의도된 안전 기본값)."""

    def test_안전필터는_고르지_않아도_적용된다(self, vfs):
        excluded = _run(
            vfs,
            [_profile("sexual", content_flag=True), _profile("danger", reputation="danger")],
            exclude_types=[],  # 아무것도 안 골랐는데도
        )
        assert excluded["sexual"]["reason"] == "content_flag"
        assert excluded["danger"]["reason"] == "reputation_danger"

    def test_안전필터가_광고비율보다_우선한다(self, vfs):
        """둘 다 걸리면 더 중요한 사유가 보고돼야 운영자가 판단할 수 있다."""
        excluded = _run(
            vfs,
            [_profile("both", ad_ratio=45.0, content_flag=True)],
            exclude_types=[_AD_RATIO_TYPE],
        )
        assert excluded["both"]["reason"] == "content_flag"
