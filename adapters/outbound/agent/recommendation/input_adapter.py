"""supervisor 입력(RecommendationRequest) → 파이프라인 입력(CampaignInput) 변환.

이 모듈이 supervisor와의 유일한 접점(anti-corruption layer)이다.
supervisor가 필드명/형태를 바꿔도 여기 한 곳만 수정하면 Step 2~7 본체는 그대로 둘 수 있다.

기준: 지오님 제안 RecommendationRequest. ad_goal/priority_factors/exclude_types는
협의 중이라 없으면 안전한 기본값으로 처리한다(있으면 그대로 활용 → 나중에 추가돼도 코드 불변).
"""

from typing import Optional, TypedDict

from adapters.outbound.agent.recommendation.state import CampaignInput


class RecommendationRequest(TypedDict, total=False):
    """supervisor가 넘겨주는 입력. total=False라 일부 키는 없을 수 있다."""

    # 항상 들어오는 3개 (고정)
    ad_concept: str
    ad_item: str
    advertiser: str
    # supervisor가 파싱한 값 (있으면 활용)
    target_categories: list[str]
    preferred_platforms: list[str]
    budget_max: Optional[int]  # 원(KRW)
    min_followers: Optional[int]
    max_followers: Optional[int]
    # 추천 sub-agent 요청 항목 (협의 중 — 없으면 기본값)
    ad_goal: Optional[str]
    priority_factors: Optional[list[str]]
    exclude_types: Optional[list[str]]


# ad_goal/priority_factors 미입력 시 기본값 → 파이프라인이 '균형 점수'로 처리
_DEFAULT_AD_GOAL = "잘 모르겠어요"
_DEFAULT_PRIORITY_FACTORS = ["균형 있게 추천받기"]

# supervisor 카테고리명(영문) → 내 키워드 추론이 잡는 한글 힌트
_CATEGORY_HINT = {
    "beauty": "뷰티",
    "fashion": "패션",
    "food": "식품",
    "fitness": "피트니스",
    "lifestyle": "라이프스타일",
    "tech": "테크",
    "travel": "여행",
    "gaming": "게임",
    "music": "음악",
    "education": "교육",
}


def _won_to_budget_bucket(won: Optional[int]) -> str:
    """budget_max(원)를 CampaignInput.budget 구간 Literal로 변환 (상한 포함 기준)."""
    if won is None:
        return "아직 정해지지 않음"
    if won < 100_000:
        return "10만원 미만"
    if won <= 500_000:
        return "10만~50만원"
    if won <= 1_000_000:
        return "50만~100만원"
    if won <= 3_000_000:
        return "100만~300만원"
    if won <= 5_000_000:
        return "300만~500만원"
    if won <= 10_000_000:
        return "500만~1000만원"
    return "1000만원 이상"


def _build_product_text(req: RecommendationRequest) -> str:
    """ad_concept + ad_item (+ 카테고리 힌트)로 카테고리 추론용 텍스트 구성."""
    parts = [req.get("ad_concept", ""), req.get("ad_item", "")]
    hints = [
        _CATEGORY_HINT[c.lower()]
        for c in (req.get("target_categories") or [])
        if c.lower() in _CATEGORY_HINT
    ]
    return " ".join(p for p in [*parts, *hints] if p).strip()


def map_input(req: RecommendationRequest) -> CampaignInput:
    """supervisor RecommendationRequest → 파이프라인 CampaignInput.

    파이프라인은 미지정 ad_goal/priority_factors/exclude_types 값에 robust하므로
    (모르는 값은 균형 점수/무시로 처리) 기본값만 안전하게 채워주면 된다.
    min/max_followers·preferred_platforms는 현재 파이프라인 미사용(향후 Step 3 필터로 확장 여지).
    """
    return {
        "product": _build_product_text(req),
        "brand": req.get("advertiser", ""),
        "budget": _won_to_budget_bucket(req.get("budget_max")),
        "ad_goal": req.get("ad_goal") or _DEFAULT_AD_GOAL,
        "priority_factors": req.get("priority_factors") or list(_DEFAULT_PRIORITY_FACTORS),
        "content_format": None,
        "post_duration": None,
        "brand_tone": None,
        "exclude_types": req.get("exclude_types"),
    }
