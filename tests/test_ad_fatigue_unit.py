"""광고 피로도의 '측정 불가'와 '반응이 낮음' 경계 고정.

배경: 피로도는 `1 − 광고 참여율 / 일반 참여율`인데 `ad_engagement_rate`의 기본값이 0.0이다.
그래서 협찬을 한 번도 안 한 프로필(`ad_post_count == 0`)이 `1 − 0/er = 1.0`이 되어
"광고 게시물 반응이 일반 게시물 대비 100% 낮아요"라는 경고를 받았다. 광고 이력이 없는
계정에 대한 명백한 거짓이고, 함께 붙는 `ad_fatigue_low_confidence`("신뢰도가 낮아요")와
서로 모순되는 이야기를 했다.

mock 13명에서는 이 경로를 밟는 inf_006(비공개)·inf_007(장기 비활동)이 활동 점검에서
먼저 걸러져 최종 출력에 안 보였다. 실데이터로 바뀌면 '활동은 하지만 광고 이력이 없는'
정상 후보에게 그대로 붙기 때문에, 더미에 기대지 않고 여기서 프로필을 직접 만들어 고정한다.
"""

import pytest

from adapters.outbound.agent.recommendation.logic import scoring
from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile


def _p(**kw) -> InfluencerProfile:
    """활동 중인 평범한 마이크로 인플루언서 — 광고 관련 필드만 케이스별로 덮어쓴다."""
    base = dict(
        influencer_id="inf_x", screen_name="@x", follower_count=50_000, category="beauty",
        engagement_rate=2.0, avg_engagement_count=1000.0, post_frequency=10,
    )
    return InfluencerProfile(**{**base, **kw})


def _flags(profile: InfluencerProfile) -> dict[str, str]:
    """flag → message. 문구까지 봐야 '무엇을 주장했는지'를 검증할 수 있다."""
    metrics = scoring.compute_quantitative_metrics(profile)
    return {w["flag"]: w["message"] for w in scoring.detect_warnings(profile, metrics, ["feed"])}


class Test측정_불가는_계산하지_않는다:
    """측정 불가를 0.0으로 두는 것도 '피로도 없음(좋음)'이라는 반대 방향의 거짓이라 None이다."""

    @pytest.mark.parametrize(
        "kw, 사유",
        [
            (dict(ad_post_count=0, ad_engagement_rate=0.0), "광고 이력 없음"),
            (dict(ad_post_count=5, ad_engagement_rate=0.0), "광고 참여율 미수집"),
            (dict(ad_post_count=5, ad_engagement_rate=1.5, engagement_rate=0.0), "일반 참여율 미수집"),
        ],
    )
    def test_지수가_None이다(self, kw, 사유):
        metrics = scoring.compute_quantitative_metrics(_p(**kw))
        assert metrics["ad_fatigue_index"] is None, f"{사유}인데 값이 계산됐다"

    @pytest.mark.parametrize(
        "kw",
        [
            dict(ad_post_count=0, ad_engagement_rate=0.0),
            dict(ad_post_count=5, ad_engagement_rate=0.0),
            dict(ad_post_count=5, ad_engagement_rate=1.5, engagement_rate=0.0),
        ],
    )
    def test_반응이_낮다고_말하지_않는다(self, kw):
        """이 버그의 본체 — 계산되지 않은 값으로 ad_fatigue_high를 만들면 안 된다."""
        flags = _flags(_p(**kw))
        assert "ad_fatigue_high" not in flags
        assert not any("낮아요" in m for m in flags.values()), "미측정인데 하락을 주장했다"

    def test_측정_불가에도_안내는_남는다(self):
        """경고가 통째로 사라지면 리포트는 metrics의 null만 보고 아무 말도 못 한다."""
        msg = _flags(_p(ad_post_count=0))["ad_fatigue_low_confidence"]
        assert "광고 게시물이 없어" in msg

    def test_측정_불가_사유를_구분해_알린다(self):
        """'협찬을 안 했다'와 '데이터를 못 모았다'는 광고주에게 다른 정보다."""
        없음 = _flags(_p(ad_post_count=0))["ad_fatigue_low_confidence"]
        미수집 = _flags(_p(ad_post_count=5, ad_engagement_rate=0.0))["ad_fatigue_low_confidence"]
        assert 없음 != 미수집
        assert "반응 데이터가 없어" in 미수집


class Test측정_가능하면_그대로_판정한다:
    """가드가 정상 케이스까지 삼키면 광고 피로도 경고 자체가 죽는다."""

    def test_광고_반응이_낮으면_경고가_붙는다(self):
        p = _p(ad_post_count=9, engagement_rate=1.2, ad_engagement_rate=0.5)
        metrics = scoring.compute_quantitative_metrics(p)
        assert metrics["ad_fatigue_index"] == pytest.approx(0.583, abs=0.001)
        assert "ad_fatigue_high" in _flags(p)

    def test_광고_반응이_일반과_비슷하면_경고가_없다(self):
        p = _p(ad_post_count=6, engagement_rate=2.0, ad_engagement_rate=1.9)
        assert "ad_fatigue_high" not in _flags(p)

    def test_광고_반응이_더_높으면_0으로_자른다(self):
        """음수 피로도는 의미가 없다 — 0.0은 여기서만 '진짜 측정된 0'이다."""
        metrics = scoring.compute_quantitative_metrics(
            _p(ad_post_count=6, engagement_rate=2.0, ad_engagement_rate=2.6)
        )
        assert metrics["ad_fatigue_index"] == 0.0

    def test_표본이_적어도_계산은_되고_문구가_다르다(self):
        """광고 1~2건은 '측정 불가'가 아니라 '신뢰도 낮음' — 기존 안내가 유지돼야 한다."""
        p = _p(ad_post_count=2, engagement_rate=2.0, ad_engagement_rate=1.8)
        metrics = scoring.compute_quantitative_metrics(p)
        assert metrics["ad_fatigue_index"] == pytest.approx(0.1, abs=0.001)
        assert "광고 게시물 수가 적어" in _flags(p)["ad_fatigue_low_confidence"]
