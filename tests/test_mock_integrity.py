"""mock 더미 데이터 자체의 정합성.

여기서 고정하는 건 "값이 그럴듯한가"가 아니라 **값끼리 어긋나지 않는가**다.
mock이 조용히 모순되면 크래시 없이 다른 테스트가 통째로 무의미해지기 때문이다.

실제로 그런 일이 있었다: `engagement_rate`가 `avg_engagement_count`와 따로 선언돼
실제값(= 참여수/팔로워)의 최대 2.45배로 부풀어 있었다. 절대 임계값을 쓰는 참여율 하드
제외가 13명 중 0명을 걸러 "임계값이 너무 관대한가?"를 한참 의심하게 만들었는데,
원인은 임계값이 아니라 mock이었다. 아래 테스트들이 그 재발을 막는다.
"""

import statistics

import pytest

from adapters.outbound.agent.recommendation.adapters.mocks import make_mock_influencers
from adapters.outbound.agent.recommendation.logic import scoring

_PROFILES = make_mock_influencers()
_IDS = [p.influencer_id for p in _PROFILES]


@pytest.mark.parametrize("profile", _PROFILES, ids=_IDS)
class Test값끼리_어긋나지_않는다:
    def test_참여율은_평균_참여수를_팔로워로_나눈_값이다(self, profile):
        """수집 파이프라인의 정의((좋아요+댓글)/팔로워)와 같은 관계를 mock도 지켜야 한다.

        이게 깨지면 절대 임계값 비교(참여율 하드 제외)가 실제 데이터와 다르게 동작한다.
        """
        expected = round(profile.avg_engagement_count / profile.follower_count * 100, 2)
        assert profile.engagement_rate == pytest.approx(expected, abs=0.01)

    def test_평균_참여수는_최근_게시물_표본의_평균이다(self, profile):
        """둘 다 있으면 같은 값을 가리켜야 한다. 표본이 비어 있는 건 정상(최근 게시물 없음)."""
        if not profile.recent_post_engagements:
            pytest.skip("최근 게시물 표본 없음 — 비공개/장기 비활동 케이스")
        assert profile.avg_engagement_count == pytest.approx(
            statistics.mean(profile.recent_post_engagements), abs=1
        )

    def test_광고_참여율이_일반_참여율을_넘지_않는다(self, profile):
        """넘으면 광고 피로도가 음수가 되어 0으로 잘린다 — 의도한 값이 아닐 가능성이 크다."""
        assert profile.ad_engagement_rate <= profile.engagement_rate

    def test_평균_댓글수가_평균_참여수를_넘지_않는다(self, profile):
        """참여수 = 좋아요 + 댓글이므로 댓글이 그보다 많을 수 없다."""
        assert profile.avg_comment_count <= profile.avg_engagement_count


class Test엣지케이스가_살아_있다:
    """각 분기를 담당하는 더미가 실제로 그 분기를 밟는지 — 값 조정으로 조용히 사라지는 걸 막는다.

    특히 광고 피로도는 `1 - ad_engagement_rate / engagement_rate`라, 참여율만 낮추고
    광고 참여율을 그대로 두면 지수가 내려가 ad_fatigue_high가 소리 없이 꺼진다.
    """

    @staticmethod
    def _flags(profile) -> set[str]:
        metrics = scoring.compute_quantitative_metrics(profile)
        return {w["flag"] for w in scoring.detect_warnings(profile, metrics, ["feed", "reels"])}

    @pytest.mark.parametrize(
        "flag",
        [
            "reels_no_history",
            "ad_ratio_high",
            "ad_fatigue_high",
            "performance_unstable",
            "cost_estimate_low_confidence",
            "ad_fatigue_low_confidence",
        ],
    )
    def test_모든_경고_flag가_최소_한_명에게서_발화한다(self, flag):
        assert any(flag in self._flags(p) for p in _PROFILES), f"{flag}를 밟는 더미가 없다"

    def test_광고_피로도_설계_케이스가_유지된다(self):
        """inf_011은 '광고 반응이 일반 대비 크게 낮은' 더미로 만들어졌다.

        광고 피로도는 두 참여율의 **비율**이라, 참여율만 낮추고 광고 참여율을 그대로 두면
        지수가 내려가 이 케이스가 소리 없이 사라진다. 값 조정 때 실제로 밟은 함정이다.
        """
        heavy = next(p for p in _PROFILES if p.influencer_id == "inf_011")
        assert "ad_fatigue_high" in self._flags(heavy)

    def test_광고_비율_경고와_하드제외가_같은_대상을_가리킨다(self):
        """임계값을 한 곳(_AD_RATIO_HIGH)에서만 관리한다는 계약."""
        warned = {p.influencer_id for p in _PROFILES if "ad_ratio_high" in self._flags(p)}
        excluded = {p.influencer_id for p in _PROFILES if scoring.has_high_ad_ratio(p)}
        assert warned == excluded == {"inf_011"}

    def test_참여율_미수집_케이스가_있다(self):
        """`0 < er` 가드가 없으면 데이터 없는 프로필이 전멸하므로, 그 분기를 밟는 더미가 필요하다."""
        nodata = [p.influencer_id for p in _PROFILES if p.engagement_rate == 0]
        assert nodata == ["inf_006"]  # 비공개 계정 — 참여 지표 수집 불가
        assert not scoring.has_low_engagement(next(p for p in _PROFILES if p.influencer_id == "inf_006"))

    def test_광고_이력_없는_케이스가_있다(self):
        """`ad_post_count == 0`은 '광고 반응이 0'이 아니라 **'광고를 한 적이 없다'**다.

        가드가 없으면 피로도가 `1 − 0/er = 1.0`이 되어 협찬 경험이 없는 계정에
        "반응이 100% 낮아요"가 붙는다. 그 분기를 밟는 더미를 여기서 고정한다.
        """
        noad = [p.influencer_id for p in _PROFILES if p.ad_post_count == 0]
        assert noad == ["inf_006", "inf_007"]
        for p in (x for x in _PROFILES if x.influencer_id in noad):
            assert scoring.compute_quantitative_metrics(p)["ad_fatigue_index"] is None
            assert "ad_fatigue_high" not in self._flags(p)


class Test분포가_현실적이다:
    def test_참여율이_실측_벤치마크_범위를_크게_벗어나지_않는다(self):
        """팔로워 분모 기준 벤치마크는 대략 1~2%대(나노는 더 높음)다.

        정확한 값을 고정하는 게 아니라, 예전처럼 3~5배 부풀어도 아무도 모르는 상태를 막는 것이다.
        """
        rates = [p.engagement_rate for p in _PROFILES if p.engagement_rate > 0]
        assert max(rates) < 5.0, "나노라도 5%를 넘으면 리치 분모 자료를 베꼈는지 의심할 것"
        micro_and_up = [
            p.engagement_rate for p in _PROFILES
            if p.engagement_rate > 0 and p.follower_count > 10_000
        ]
        assert max(micro_and_up) < 4.0, "1만 팔로워 초과에서 4%대는 팔로워 분모 산식으론 비현실적"

    def test_팔로워가_많을수록_참여율이_낮은_경향이_유지된다(self):
        """나노가 가장 높고 매크로가 가장 낮아야 한다 — 뒤집히면 값 조정이 잘못된 것이다."""
        nano = next(p for p in _PROFILES if p.follower_count <= 10_000)
        macros = [p for p in _PROFILES if p.follower_count > 100_000 and p.engagement_rate > 0]
        assert nano.engagement_rate > max(p.engagement_rate for p in macros)
