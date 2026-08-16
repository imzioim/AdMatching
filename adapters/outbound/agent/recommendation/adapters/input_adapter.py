"""supervisor 입력(RecommendationRequest) → 파이프라인 입력(CampaignInput) 변환.

이 모듈이 supervisor와의 유일한 접점(anti-corruption layer)이다.
supervisor가 필드명/형태를 바꿔도 여기 한 곳만 수정하면 추천 본체는 그대로 둘 수 있다.

기준: 필수 입력은 ad_concept/ad_item/advertiser/
ad_goal/priority_factors 5개로, CampaignInput '필수 5개' 계약과 대응한다(빠지면 타입
체커가 잡는다).
"""

from typing import Optional, Required, TypedDict, cast, get_args

from adapters.outbound.agent.recommendation.logic.scoring import normalize_budget_label
from adapters.outbound.agent.recommendation.logic.schema import (
    AdGoal,
    BudgetRange,
    ExcludeType,
    CampaignInput,
    ContentFormat,
    PostDuration,
)

# budget 라벨(문자열)이 유효한 BudgetRange인지 런타임 검증용.
_VALID_BUDGETS = frozenset(get_args(BudgetRange))
# ad_goal이 유효한 AdGoal인지 런타임 검증용.
_VALID_AD_GOALS = frozenset(get_args(AdGoal))
# exclude_types 각 항목이 유효한 ExcludeType인지 런타임 검증용.
_VALID_EXCLUDE_TYPES = frozenset(get_args(ExcludeType))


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
    budget: Optional[BudgetRange]  # 예산 구간 라벨. 있으면 budget_max보다 우선(무손실 경로)
    min_followers: Optional[int]
    max_followers: Optional[int]
    # 추천 sub-agent 요청 항목 (협의 중 — 없으면 무시)
    exclude_types: Optional[list[str]]
    # 광고주가 직접 지정한 경쟁사 브랜드명. 없으면 경쟁사 하드 필터는 적용되지 않는다.
    competitor_brands: Optional[list[str]]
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


def _resolve_budget(req: RecommendationRequest) -> str:
    """예산 구간 결정 — 라벨(budget)이 기본 경로, budget_max(원)는 폴백.

    라벨은 **정규화한 뒤** 대조한다. 표기 흔들림(물결 변형·앞뒤 공백) 하나로 라벨이
    무효가 되면 '아직 정해지지 않음'(상한 없음)으로 떨어져 **예산 조건이 통째로
    사라진다** — 크래시가 없어 더 안 보인다. `relax_budget`도 같은 정규화를 쓴다.

    지금 supervisor 경로에서는 흔들린 라벨이 여기까지 오지 않는다. UI 선택값은 context로
    직접 오고(LLM을 안 거친다), 재시도 override는 `recommendation_tool`이 먼저 정규화해
    유효할 때만 넘긴다. 그래도 여기서 막는 건 **경계가 호출자를 가리지 않기 때문**이다 —
    지금 호출자가 하나뿐이라는 사실에 기대면, 다음 호출자가 생길 때 조용히 뚫린다.

    int 폴백은 라벨이 아예 없거나 정규화로도 못 살릴 때만 탄다(경계값 손실 가능:
    '10만원 미만'의 상한 100,000이 되돌릴 때 '10만~50만원'으로 한 칸 밀린다).
    """
    label = normalize_budget_label(req.get("budget"))
    if label in _VALID_BUDGETS:
        return label
    return _won_to_budget_bucket(req.get("budget_max"))


def _split_exclude_types(raw: Optional[list[str]]) -> tuple[list[str], list[str]]:
    """제외 유형을 (아는 것, 모르는 것)으로 가른다.

    모르는 값은 `dimension_tools`의 멤버십 검사(`in exclude`)에서 **조용히 안 걸린다** —
    광고주는 제외했다고 믿는데 그 유형이 그대로 추천된다. 그래서 여기서 갈라내고,
    버린 목록도 함께 돌려줘 하드필터 단계가 요약에 남길 수 있게 한다.
    (조용히 버리면 그것대로 안 보이므로, 버리는 것과 알리는 것을 한 쌍으로 둔다.)

    정상 경로에선 UI 선택값이 context로 그대로 오므로 항상 비어 있다. supervisor가
    재시도하며 exclude_types를 직접 타이핑할 때만 채워질 수 있다.
    """
    if not raw:
        return [], []
    known = [t for t in raw if t in _VALID_EXCLUDE_TYPES]
    unknown = [t for t in raw if t not in _VALID_EXCLUDE_TYPES]
    return known, unknown


def _resolve_ad_goal(goal: str) -> str:
    """ad_goal을 유효한 AdGoal로 정규화 — 미매칭 시 '잘 모르겠어요'(균형)로 방어.

    UI에서 '기타(직접 입력)'를 제거해 정상 경로에선 항상 유효하지만, supervisor가
    예상 밖 값을 보내도 조용한 오작동 대신 균형 처리로 떨어지게 한다. (scoring의
    _ad_goal_score도 미매칭을 균형 평균으로 처리하므로 동작은 동일, 타입만 정직해짐)
    """
    return goal if goal in _VALID_AD_GOALS else "잘 모르겠어요"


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

    필드별 처리:
      - `budget`      라벨을 정규화해 쓰고, 못 살리면 `budget_max`(원)를 구간으로 환산한다.
                      둘 다 없으면 '아직 정해지지 않음'. **`budget_max`는 입력 전용이라
                      결과에 실리지 않는다** — 파이프라인은 구간 라벨만 쓴다.
      - `ad_goal`     `AdGoal`에 없으면 '잘 모르겠어요'(균형)로 떨어뜨린다.
      - `exclude_types`  `ExcludeType`에 있는 것만 남기고, 나머지는
                      `unrecognized_exclude_types`로 갈라 내보낸다(무시된 사실을 알리기 위해).
      - `content_format` supervisor UI 라벨(한글)을 내부 코드(feed/reels/story/live)로 정규화.
      - `post_duration`  스토리 전용 "" 빈값을 None으로 흡수.
      - `content_tone`   이름만 바꿔 `brand_tone`으로 매핑.
      - `priority_factors`  그대로 전달(모르는 라벨은 소비 지점이 알아서 무시한다).

    `min/max_followers`·`preferred_platforms`·`target_audience`·`ad_themes`는 현재 파이프라인
    미사용이라 결과에 넣지 않는다(supervisor는 계약 유지를 위해 보내지만 여기서 끊는다).
    """
    # 경계(anti-corruption)에서 신뢰된 supervisor 문자열을 CampaignInput 타입으로 확정한다.
    # (budget/ad_goal/priority_factors/exclude_types는 느슨한 str → 엄격한 Literal 변환)
    known_excludes, unknown_excludes = _split_exclude_types(req.get("exclude_types"))
    return cast(CampaignInput, {
        "ad_concept": req["ad_concept"],
        "product": _build_product_text(req),
        "brand": req["advertiser"],
        "budget": _resolve_budget(req),
        "ad_goal": _resolve_ad_goal(req["ad_goal"]),
        "priority_factors": list(req["priority_factors"]),
        "content_format": _normalize_content_format(req.get("content_format")),
        "post_duration": req.get("post_duration") or None,  # 스토리 전용 "" → None
        "brand_tone": req.get("content_tone"),  # supervisor content_tone → 내부 brand_tone
        "exclude_types": known_excludes or None,
        "unrecognized_exclude_types": unknown_excludes or None,
        "competitor_brands": req.get("competitor_brands"),
    })
