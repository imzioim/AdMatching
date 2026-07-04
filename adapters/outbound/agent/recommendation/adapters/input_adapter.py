"""supervisor 입력(RecommendationRequest) → 파이프라인 입력(CampaignInput) 변환.

이 모듈이 supervisor와의 유일한 접점(anti-corruption layer)이다.
supervisor가 필드명/형태를 바꿔도 여기 한 곳만 수정하면 추천 본체는 그대로 둘 수 있다.

기준: 필수 입력은 ad_concept/ad_item/advertiser/
ad_goal/priority_factors 5개로, CampaignInput '필수 5개' 계약과 대응한다(빠지면 타입
체커가 잡는다).
"""

from typing import Optional, Required, TypedDict, cast

from adapters.outbound.agent.recommendation.logic.schema import (
    CampaignInput,
    ContentFormat,
    PostDuration,
)


class RecommendationRequest(TypedDict, total=False):
    """supervisor가 넘겨주는 입력. total=False라 선택 키는 없을 수 있다.

    Required[...]로 표시한 키는 supervisor가 반드시 채워 넘긴다(빠지면 타입 체커가 잡는다).
    """

    # 필수 입력 — CampaignInput '필수 5개' 계약과 대응 (concept+item→product, advertiser→brand)
    ad_concept: Required[str]
    ad_item: Required[str]
    advertiser: Required[str]
    ad_goal: Required[str]
    priority_factors: Required[list[str]]
    # supervisor가 파싱한 값 (있으면 활용)
    target_categories: list[str]
    preferred_platforms: list[str]
    budget_max: Optional[int]  # 원(KRW) — 없으면 '아직 정해지지 않음'
    min_followers: Optional[int]
    max_followers: Optional[int]
    # 추천 sub-agent 요청 항목 (협의 중 — 없으면 무시)
    exclude_types: Optional[list[str]]
    # 세부 조건 (선택) — CampaignInput 세부조건과 대응.
    # content_format은 supervisor UI 표시 라벨(한글)이라 map_input에서 코드로 정규화한다.
    content_format: Optional[list[str]]
    post_duration: Optional[PostDuration]
    content_tone: Optional[str]  # supervisor 필드명 → 파이프라인 CampaignInput.brand_tone으로 매핑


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
    parts = [req["ad_concept"], req["ad_item"]]
    hints = [
        _CATEGORY_HINT[c.lower()]
        for c in (req.get("target_categories") or [])
        if c.lower() in _CATEGORY_HINT
    ]
    return " ".join(p for p in [*parts, *hints] if p).strip()


# supervisor UI 콘텐츠 형식 표시 라벨 → 내부 ContentFormat 코드.
# 라벨이 파일마다 다를 수 있어(예: "피드 포스트+사진"/"피드") 키워드로 흡수한다.
def _normalize_content_format(labels: Optional[list[str]]) -> Optional[list[ContentFormat]]:
    if not labels:
        return None
    out: list[ContentFormat] = []
    for label in labels:
        s = str(label).lower()
        code: Optional[ContentFormat] = (
            "feed" if ("피드" in label or "feed" in s)
            else "reels" if ("릴스" in label or "reels" in s)
            else "story" if ("스토리" in label or "story" in s)
            else "live" if ("라이브" in label or "live" in s)
            else None
        )
        if code is not None and code not in out:
            out.append(code)
    return out or None


def map_input(req: RecommendationRequest) -> CampaignInput:
    """supervisor RecommendationRequest → 파이프라인 CampaignInput.

    ad_goal·priority_factors는 필수 입력이라 그대로 전달한다(기본값 fallback 없음).
    budget_max는 없으면 '아직 정해지지 않음', exclude_types는 없으면 무시(None).
    content_format은 supervisor UI 라벨(한글)을 내부 코드(feed/reels/story/live)로 정규화한다.
    post_duration은 스토리 전용 "" 빈값을 None으로 흡수한다. content_tone은 brand_tone으로 매핑.
    min/max_followers·preferred_platforms는 현재 파이프라인 미사용(향후 필터 단계로 확장 여지).
    """
    # 경계(anti-corruption)에서 신뢰된 supervisor 문자열을 CampaignInput 타입으로 확정한다.
    # (budget/ad_goal/priority_factors/exclude_types는 느슨한 str → 엄격한 Literal 변환)
    return cast(CampaignInput, {
        "ad_concept": req["ad_concept"],
        "product": _build_product_text(req),
        "brand": req["advertiser"],
        "budget": _won_to_budget_bucket(req.get("budget_max")),
        "ad_goal": req["ad_goal"],
        "priority_factors": list(req["priority_factors"]),
        "content_format": _normalize_content_format(req.get("content_format")),
        "post_duration": req.get("post_duration") or None,  # 스토리 전용 "" → None
        "brand_tone": req.get("content_tone"),  # supervisor content_tone → 내부 brand_tone
        "exclude_types": req.get("exclude_types"),
    })
