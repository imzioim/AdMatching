"""카테고리 적합도 — 임베딩 유사도를 대체하는 룰 매칭.

이 두 함수는 선발 점수의 `product_brand_fit_score`를 만들고(`compute_base_scores`),
우선 고려 요소 '광고 아이템과의 높은 적합도'에도 쓰인다. 즉 **후보 순위를 직접 가른다.**

그런데 mock 13명으로는 분기가 다 밟히지 않는다 — `top_hashtags`가 채워진 더미가
하나뿐이고 그마저 주 카테고리가 일치해 1.0으로 먼저 걸려서, **부분 일치(0.6)가 한 번도
발동하지 않는다.** 파이프라인을 태워 검증할 수 없는 순수 함수라 여기서 직접 고정한다.

(추후 bge-m3 임베딩으로 교체 예정 — 그때 이 테스트가 '무엇을 대체하는 것이었나'를 알려준다.)
"""

import pytest

from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile
from adapters.outbound.agent.recommendation.logic.scoring import (
    category_fit_score,
    infer_target_category,
)


def _profile(category: str, *hashtags: str) -> InfluencerProfile:
    """카테고리와 해시태그만 다른 최소 프로필 — 다른 필드는 판정에 안 쓰인다."""
    return InfluencerProfile(
        influencer_id="x",
        screen_name="@x",
        follower_count=50_000,
        category=category,
        top_hashtags=hashtags,
    )


class Test타겟_카테고리_추론:
    """제품·브랜드 텍스트에서 카테고리 키워드가 몇 개 걸리는지 세어 고른다."""

    def test_제품_설명에서_추론한다(self):
        assert infer_target_category("수분 크림 스킨케어", "그린코스메틱") == "beauty"

    def test_브랜드명도_함께_본다(self):
        """제품명이 밋밋해도 브랜드에 단서가 있을 수 있다 — 둘을 합쳐서 센다."""
        assert infer_target_category("신제품", "그린코스메틱") == "beauty"

    def test_키워드가_더_많이_걸린_카테고리를_고른다(self):
        """여러 분야가 섞인 문구에서도 하나를 정해야 점수 기준이 생긴다."""
        # beauty 3개(화장품·스킨케어·뷰티) vs fashion 1개(패션)
        assert infer_target_category("화장품 스킨케어 뷰티 패션 아이템", "브랜드") == "beauty"

    def test_아무_키워드도_없으면_None(self):
        """추론 실패를 None으로 정직하게 돌려준다 — 임의 카테고리를 찍지 않는다."""
        assert infer_target_category("신제품 출시", "회사") is None

    def test_대소문자를_가리지_않는다(self):
        assert infer_target_category("IT 디지털 기기", "브랜드") == "tech"


class Test카테고리_적합도:
    """네 단계로 갈린다: 추론실패 0.5 / 완전일치 1.0 / 부분일치 0.6 / 무관 0.2."""

    def test_타겟을_모르면_중립_05(self):
        """추론 실패를 0으로 두면 전원이 똑같이 깎여 순위가 무의미해진다."""
        assert category_fit_score(_profile("beauty"), None) == 0.5

    def test_주_카테고리가_같으면_10(self):
        assert category_fit_score(_profile("beauty"), "beauty") == 1.0

    def test_카테고리는_달라도_해시태그가_걸리면_06(self):
        """본업은 다른데 그 분야도 다루는 경우 — 예: 패션 인플루언서가 메이크업도 올린다.

        전문가(1.0)만은 못해도 무관한 계정(0.2)보다는 낫다는 판단이다.
        mock으로는 이 분기가 한 번도 밟히지 않아 여기서만 고정된다.
        """
        assert category_fit_score(_profile("fashion", "코디", "메이크업"), "beauty") == 0.6

    def test_해시태그가_타겟_분야와_무관하면_02(self):
        assert category_fit_score(_profile("fashion", "코디", "데일리룩"), "beauty") == 0.2

    def test_해시태그가_없으면_02(self):
        """판단할 근거가 없는 것과 '무관함이 확인된 것'을 같게 취급한다(현재 룰의 한계)."""
        assert category_fit_score(_profile("fashion"), "beauty") == 0.2

    @pytest.mark.parametrize("tag", ["메이크업", "데일리메이크업", "가을메이크업룩"])
    def test_붙여_쓴_해시태그도_잡는다(self, tag):
        """실제 해시태그는 '데일리메이크업'처럼 붙여 쓰므로 부분 포함으로 본다."""
        assert category_fit_score(_profile("fashion", tag), "beauty") == 0.6

    def test_모르는_타겟_카테고리는_02로_떨어진다(self):
        """_CATEGORY_KEYWORDS에 없는 값이 오면 비교할 키워드가 없다."""
        assert category_fit_score(_profile("beauty", "스킨케어"), "unknown") == 0.2


class Test현재_룰의_한계:
    """고칠 대상이 아니라 **알고 쓰기 위해** 고정한다. 임베딩으로 교체하면 함께 사라진다."""

    def test_영문_해시태그는_안_걸린다(self):
        """키워드 표가 대부분 한글이라, 같은 뜻이어도 영문 태그는 무관(0.2)으로 떨어진다.

        `#makeup`만 다는 뷰티 인플루언서가 뷰티 캠페인에서 손해를 본다.
        """
        assert category_fit_score(_profile("fashion", "메이크업"), "beauty") == 0.6
        assert category_fit_score(_profile("fashion", "MAKEUP"), "beauty") == 0.2

    @pytest.mark.parametrize("tag", ["outfit", "fitness", "edit"])
    def test_짧은_영문_키워드가_오탐을_만든다(self, tag):
        """tech 키워드에 `"it"`이 있어 그 두 글자를 품은 **아무 영어 단어**나 걸린다.

        `#outfit`을 다는 패션 인플루언서가 테크 캠페인에서 무관(0.2)이 아니라
        부분일치(0.6)를 받는다. 부분 포함 매칭에 단어 경계가 없어서다.
        """
        assert category_fit_score(_profile("fashion", tag), "tech") == 0.6


class Test순위가_실제로_갈린다:
    """점수 자체보다 '순서가 뒤집히지 않는가'가 이 함수의 계약이다."""

    def test_전문가_부분일치_무관_순으로_정렬된다(self):
        expert = category_fit_score(_profile("beauty"), "beauty")
        partial = category_fit_score(_profile("fashion", "메이크업"), "beauty")
        unrelated = category_fit_score(_profile("tech"), "beauty")
        assert expert > partial > unrelated

    def test_추론_실패는_부분일치와_무관_사이에_놓인다(self):
        """'모르겠다'가 '무관하다'보다 낮으면, 카테고리를 못 읽은 캠페인이 통째로 손해를 본다."""
        unknown = category_fit_score(_profile("beauty"), None)
        partial = category_fit_score(_profile("fashion", "메이크업"), "beauty")
        unrelated = category_fit_score(_profile("tech"), "beauty")
        assert partial > unknown > unrelated
