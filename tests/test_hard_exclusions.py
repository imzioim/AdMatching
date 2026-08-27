"""check_hard_exclusions — 광고주가 고른 제외 유형이 실제로 후보를 걸러내는지.

배경: exclude_types 선택지 9개 중 광고주 선택으로 실제 제외되는 항목이 하나도 없던 시절이
길었다. 지금은 셋이 동작하며, 각각의 판정 기준을 여기서 고정한다.
  - 광고 비율: 경고(ad_ratio_high)와 **같은** 임계값(scoring._AD_RATIO_HIGH)을 쓴다.
    둘이 다른 기준을 쓰면 설명할 수 없는 결과가 나오므로 술어만 공개해 한 곳에서 관리한다.
  - 참여율: 팔로워 구간별 하한(벤치마크 평균의 절반).
  - 경쟁사: 광고주가 지정한 브랜드 목록과 협업 이력을 대조. 카테고리로 추론하지 않는다.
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
_LOW_ER_TYPE = "팔로워 수 대비 참여율이 낮은 계정"
_COMPETITOR_TYPE = "최근 경쟁사 광고 이력이 있는 계정"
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
             reputation: str = "clean", followers: int = 50_000,
             er: float = 5.0, collabs: tuple[str, ...] = ()) -> InfluencerProfile:
    """기본값은 어떤 필터에도 안 걸리는 '정상' 프로필 — 각 테스트가 관심 있는 값만 덮어쓴다."""
    return InfluencerProfile(
        influencer_id=iid, screen_name=f"@{iid}", follower_count=followers, category="beauty",
        engagement_rate=er, collaborated_brands=collabs,
        ad_post_ratio=ad_ratio, content_flag=content_flag, reputation_flag=reputation,  # type: ignore[arg-type]
    )


def _run(vfs: dict[str, Any], profiles: list[InfluencerProfile],
         exclude_types: Optional[list[str]] = None,
         competitor_brands: Optional[list[str]] = None) -> dict[str, dict]:
    """check_hard_exclusions를 단독 실행하고 {influencer_id: 제외항목} 으로 돌려준다."""
    vfs["/candidates.json"] = [
        {"influencer_id": p.influencer_id, "screen_name": p.screen_name,
         "base_score": 0.5, "budget_status": "budget_fit"}
        for p in profiles
    ]
    brief = {"budget": "100만~300만원", "brand": "그린코스메틱", "exclude_types": exclude_types,
             "competitor_brands": competitor_brands}
    tools = build_recommendation_tools(_FakeRepo(profiles), brief, llm_client=None)  # type: ignore[arg-type]
    next(t for t in tools if t.name == "check_hard_exclusions").invoke({})
    return {e["influencer_id"]: e for e in vfs["/excluded.json"]}


def _summary(vfs: dict[str, Any], profiles: list[InfluencerProfile], **kw) -> str:
    """_run과 같되 tool의 요약 문자열을 돌려준다(LLM에게 보고되는 내용)."""
    vfs["/candidates.json"] = [
        {"influencer_id": p.influencer_id, "screen_name": p.screen_name,
         "base_score": 0.5, "budget_status": "budget_fit"}
        for p in profiles
    ]
    brief = {"budget": "100만~300만원", "brand": "그린코스메틱", **kw}
    tools = build_recommendation_tools(_FakeRepo(profiles), brief, llm_client=None)  # type: ignore[arg-type]
    return next(t for t in tools if t.name == "check_hard_exclusions").invoke({})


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


class Test참여율_하드제외:
    """'팔로워 수 대비 참여율이 낮은 계정' — 구간별 하한(나노 1.0 / 마이크로 0.5 / 매크로 0.4%).

    ⚠️ mock 13명(ER 2.1~6.8%)으로는 이 필터가 한 명도 자르지 않는다. mock의 ER 스케일이
    실제 팔로워 분모 벤치마크(0.86~2.19%)보다 3~5배 높게 생성돼 있어서다. 그래서 여기서는
    저ER 픽스처를 직접 만들어 검증한다 — 임계값을 mock에 맞춰 올리면 후보가 90% 사라진다.
    """

    @pytest.mark.parametrize(
        "followers, er, excluded_expected",
        [
            # 나노(1만 이하) 하한 1.0%
            (9_000, 0.9, True),
            (9_000, 1.0, False),   # 경계는 '미만'만 제외
            (9_000, 1.1, False),
            # 마이크로(10만 이하) 하한 0.5%
            (50_000, 0.4, True),
            (50_000, 0.5, False),
            # 매크로(10만~100만) 하한 0.4%
            (600_000, 0.3, True),
            (600_000, 0.4, False),
            # 메가(100만 초과) 하한 0.45% — 매크로보다 통상 ER이 높아 하한도 조금 높다
            (2_000_000, 0.4, True),    # 매크로였다면 통과했을 값
            (2_000_000, 0.45, False),
        ],
    )
    def test_구간별_하한_미만이면_제외된다(self, vfs, followers, er, excluded_expected):
        excluded = _run(vfs, [_profile("x", followers=followers, er=er)],
                        exclude_types=[_LOW_ER_TYPE])
        assert ("x" in excluded) is excluded_expected

    def test_같은_참여율이라도_팔로워_구간에_따라_갈린다(self, vfs):
        """이 필터의 핵심 — ER 0.45%는 마이크로에선 '낮음'이지만 매크로에선 정상이다."""
        excluded = _run(
            vfs,
            [_profile("micro", followers=50_000, er=0.45),
             _profile("macro", followers=600_000, er=0.45)],
            exclude_types=[_LOW_ER_TYPE],
        )
        assert "micro" in excluded
        assert "macro" not in excluded

    def test_참여율이_0이면_미수집으로_보고_제외하지_않는다(self, vfs):
        """engagement_rate 기본값이 0.0이라 '0 < er' 게이트가 없으면 데이터 없는 프로필이 전멸한다."""
        excluded = _run(vfs, [_profile("nodata", er=0.0)], exclude_types=[_LOW_ER_TYPE])
        assert excluded == {}

    def test_고르지_않으면_제외되지_않는다(self, vfs):
        excluded = _run(vfs, [_profile("low", followers=50_000, er=0.2)], exclude_types=[])
        assert excluded == {}

    def test_제외_사유에_참여율과_구간_기준이_드러난다(self, vfs):
        excluded = _run(vfs, [_profile("low", followers=50_000, er=0.2)],
                        exclude_types=[_LOW_ER_TYPE])
        assert excluded["low"]["reason"] == "engagement_low"
        assert "0.2%" in excluded["low"]["detail"]
        assert "0.5%" in excluded["low"]["detail"]  # 적용된 구간 기준

    def test_mock에_저참여율_케이스가_정확히_하나_있다(self, vfs):
        """mock만으로도 이 필터가 동작하는지 확인할 수 있어야 한다.

        예전에는 13명 중 0명이 걸려 mock으로는 검증이 불가능했다. 원인은 임계값이 아니라
        mock의 engagement_rate가 avg_engagement_count와 따로 선언돼 실제값의 최대 2.45배로
        부풀어 있던 것이었다(자세한 규칙은 tests/test_mock_integrity.py).
        """
        from adapters.outbound.agent.recommendation.adapters.mocks import make_mock_influencers

        low = [p.influencer_id for p in make_mock_influencers() if scoring.has_low_engagement(p)]
        assert low == ["inf_010"]  # 매크로 600k, ER 0.30% < 구간 하한 0.40%


class Test경쟁사_하드제외:
    """광고주가 지정한 경쟁사 목록과 협업 이력을 대조한다.

    카테고리로 추론하지 않는 이유: classify_brand_category는 브랜드명에 카테고리 단어가
    들어있는지만 보므로 '내추럴뷰티'는 걸리고 '퓨어스킨'은 안 걸린다 — 판정이 작명에 좌우된다.
    """

    def test_지정한_경쟁사와_협업했으면_제외된다(self, vfs):
        excluded = _run(
            vfs,
            [_profile("rival", collabs=("내추럴뷰티",)), _profile("clean", collabs=("데일리룩",))],
            exclude_types=[_COMPETITOR_TYPE],
            competitor_brands=["내추럴뷰티"],
        )
        assert "rival" in excluded
        assert excluded["rival"]["reason"] == "competitor_detected"
        assert "clean" not in excluded

    @pytest.mark.parametrize(
        "collab, target",
        [
            ("내추럴 뷰티", "내추럴뷰티"),      # 협업 이력에 공백
            ("내추럴뷰티", "내추럴 뷰티"),      # 입력에 공백
            ("NaturalBeauty", "naturalbeauty"),  # 대소문자
            ("그린코스메틱 코리아", "그린코스메틱"),  # 부분 포함(법인명 꼬리표)
        ],
    )
    def test_표기가_달라도_매칭된다(self, vfs, collab, target):
        excluded = _run(vfs, [_profile("x", collabs=(collab,))],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=[target])
        assert "x" in excluded

    def test_목록이_없으면_유형을_골라도_적용되지_않는다(self, vfs):
        """경쟁사를 모르면 판정할 수 없다 — 근거 없이 제외하지 않는다."""
        excluded = _run(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=None)
        assert excluded == {}

    def test_목록이_없어_건너뛴_사실을_요약에_남긴다(self, vfs):
        """조용히 넘기면 광고주는 걸러졌다고 믿는다 — 상위 에이전트가 보고할 수 있어야 한다."""
        summary = _summary(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                           exclude_types=[_COMPETITOR_TYPE], competitor_brands=None)
        assert "건너뛰었습니다" in summary

    def test_한_글자만_입력하면_적용되지_않는다(self, vfs):
        """부분 포함 매칭이라 1글자는 아무 브랜드에나 걸린다 — 무차별 제거를 막는다."""
        excluded = _run(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=["내"])
        assert excluded == {}

    def test_한_글자만_입력해도_건너뛴_사실을_알린다(self, vfs):
        """목록이 비었을 때와 같은 이유로 안내가 필요하다.

        종전에는 원본 목록이 비었는지만 봐서, 1글자를 넣으면 **안내 없이 조용히**
        아무도 걸러지지 않았다. 광고주 입장에선 목록을 채웠는데 아무 말이 없는 상태다.
        """
        summary = _summary(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                           exclude_types=[_COMPETITOR_TYPE], competitor_brands=["내"])
        assert "건너뛰었습니다" in summary
        assert "한 글자" in summary, "목록 없음과 구분되는 사유가 드러나야 한다"

    def test_쓸_수_있는_이름과_한_글자가_섞이면_적용하고_버린_수를_알린다(self, vfs):
        """일부만 버려진 경우 — 필터는 동작하되 무엇이 빠졌는지 보고한다."""
        excluded = _run(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=["내추럴뷰티", "그"])
        assert "x" in excluded  # 정상 이름으로는 판정된다

        summary = _summary(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                           exclude_types=[_COMPETITOR_TYPE], competitor_brands=["내추럴뷰티", "그"])
        assert "건너뛰었습니다" not in summary  # 건너뛴 게 아니다
        assert "1개" in summary and "한 글자" in summary

    def test_공백은_길이_판정_전에_제거된다(self, vfs):
        """'L G'는 정규화 후 'lg'(2글자)라 살아남는다 — 짧은 영문 브랜드가 잘리면 안 된다."""
        excluded = _run(vfs, [_profile("x", collabs=("LG생활건강",))],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=["L G"])
        assert "x" in excluded

    def test_유형을_고르지_않았으면_건너뜀_안내도_하지_않는다(self, vfs):
        summary = _summary(vfs, [_profile("x")], exclude_types=[], competitor_brands=None)
        assert "건너뛰었습니다" not in summary

    def test_유형을_고르지_않으면_목록이_있어도_적용되지_않는다(self, vfs):
        excluded = _run(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                        exclude_types=[], competitor_brands=["내추럴뷰티"])
        assert excluded == {}

    def test_한_글자_입력은_무시한다(self, vfs):
        """1글자는 아무 브랜드명에나 걸려 후보를 무차별 제거한다."""
        excluded = _run(vfs, [_profile("x", collabs=("내추럴뷰티",))],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=["뷰"])
        assert excluded == {}

    def test_협업_이력이_없으면_제외되지_않는다(self, vfs):
        excluded = _run(vfs, [_profile("x", collabs=())],
                        exclude_types=[_COMPETITOR_TYPE], competitor_brands=["내추럴뷰티"])
        assert excluded == {}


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
