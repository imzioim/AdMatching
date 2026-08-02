"""Supervisor 예외 대응 툴.

파이프라인 각 단계에서 문제가 발생했을 때 Supervisor LLM이 상황에 맞게 선택하는 툴들.
- parse 실패 대응: ask_for_clarification, use_default_category, use_default_platform
- 추천 결과 없음 대응: relax_budget, expand_categories, ask_for_new_conditions
  (팔로워 범위는 예산이 자동 결정하므로 relax_followers 없음)
- 리포트 실패 대응: regenerate_report, request_korean_output
"""

import json
import re
import unicodedata
from typing import Optional, get_args

from langchain_core.tools import tool

from adapters.outbound.agent.supervisor.parse_tools import VALID_CATEGORIES, VALID_PLATFORMS
from adapters.outbound.agent.recommendation.logic.schema import BudgetRange
from adapters.outbound.agent.recommendation.logic.scoring import budget_max_won

# 예산 완화 사다리 — 추천이 실제로 쓰는 값이 구간 라벨이므로 라벨 단위로 한 칸씩 올린다.
# (int budget_max를 2배 하는 방식은 무의미했다: map_input이 라벨을 우선하므로 라벨이 그대로면
#  완화가 반영되지 않는다.) '아직 정해지지 않음'은 구간이 아니라 사다리에서 제외한다.
_BUDGET_UNDECIDED = "아직 정해지지 않음"
_BUDGET_LADDER: tuple[str, ...] = tuple(
    b for b in get_args(BudgetRange) if b != _BUDGET_UNDECIDED
)

# 사다리는 BudgetRange의 '선언 순서 = 예산 오름차순'이라는 암묵 규약에 의존한다. 규약이 깨진 채
# 배포되면 완화가 아니라 예산 필터 해제로 폭주하므로(상한 None = 무제한), import 시점에 못 박는다.
_LADDER_CAPS = [budget_max_won(b) for b in _BUDGET_LADDER]
assert _LADDER_CAPS[-1] is None and all(c is not None for c in _LADDER_CAPS[:-1]), (
    "BudgetRange와 scoring._BUDGET_MAX_WON의 키가 어긋났습니다. "
    "예산 구간을 추가·변경했다면 금액표도 함께 갱신하세요."
)
assert all(a < b for a, b in zip(_LADDER_CAPS[:-2], _LADDER_CAPS[1:-1])), (
    "BudgetRange 선언 순서가 예산 오름차순이 아닙니다(완화 방향이 뒤집힙니다)."
)

# 라벨 표기 흔들림 흡수용 — LLM은 예산 라벨을 구조화 필드가 아니라 평문에서 **재타이핑**해 넘긴다.
# 물결(전각/유니코드 변형)·하이픈·앞뒤 공백 하나로 완화가 통째로 막히면 안 된다.
_TILDE_LOOKALIKES = ("∼", "〜", "－", "-", "–", "—")


def _normalize_budget_label(raw: Optional[str]) -> str:
    """예산 라벨의 표기 변형(전각 문자·물결 변형·공백)을 BudgetRange 표기로 정규화한다."""
    s = unicodedata.normalize("NFKC", str(raw or "")).strip()  # 전각 숫자·전각 물결(～) 흡수
    for ch in _TILDE_LOOKALIKES:
        s = s.replace(ch, "~")
    return re.sub(r"\s*~\s*", "~", s)  # '10만 ~ 50만원' → '10만~50만원'


def _bucket_from_won(won: Optional[int]) -> Optional[str]:
    """budget_max(원)로 현재 구간을 역추론 — 라벨이 유실된 입력에서도 완화가 가능하게 하는 폴백."""
    if won is None:
        return None
    for label, cap in zip(_BUDGET_LADDER, _LADDER_CAPS):
        if cap is None or won <= cap:
            return label
    return _BUDGET_LADDER[-1]


_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Beauty": ["뷰티", "화장품", "스킨케어", "메이크업", "립스틱", "파운데이션", "beauty", "cosmetic", "skincare"],
    "Fashion": ["패션", "의류", "옷", "가방", "신발", "액세서리", "fashion", "clothing", "apparel"],
    "Tech": ["테크", "기술", "전자", "IT", "앱", "소프트웨어", "가전", "tech", "gadget", "software"],
    "Food": ["식품", "음식", "음료", "먹거리", "요리", "베이커리", "food", "beverage", "snack"],
    "Travel": ["여행", "관광", "호텔", "항공", "숙박", "travel", "tourism", "hotel"],
    "Fitness": ["피트니스", "헬스", "운동", "다이어트", "요가", "fitness", "gym", "workout", "health"],
    "Gaming": ["게임", "gaming", "게이밍", "e스포츠", "콘솔", "game"],
    "Music": ["음악", "뮤직", "악기", "공연", "music", "concert", "audio"],
    "Education": ["교육", "학습", "강의", "공부", "튜터링", "education", "learning", "study"],
    "Lifestyle": ["라이프스타일", "생활", "인테리어", "홈", "친환경", "lifestyle", "home", "eco"],
}

_CATEGORY_DEFAULT_PLATFORMS: dict[str, list[str]] = {
    "Beauty": ["instagram", "youtube"],
    "Fashion": ["instagram", "tiktok"],
    "Tech": ["youtube", "blog"],
    "Food": ["instagram", "youtube"],
    "Travel": ["instagram", "youtube"],
    "Fitness": ["instagram", "youtube"],
    "Gaming": ["youtube", "tiktok"],
    "Music": ["instagram", "youtube"],
    "Education": ["youtube", "blog"],
    "Lifestyle": ["instagram", "blog"],
}

_AUDIENCE_PLATFORM_HINTS: dict[str, list[str]] = {
    "10대": ["tiktok", "youtube"],
    "20대": ["instagram", "youtube", "tiktok"],
    "30대": ["instagram", "youtube", "blog"],
    "40대": ["blog", "instagram"],
    "직장인": ["instagram", "blog"],
    "학생": ["tiktok", "youtube"],
    "주부": ["instagram", "blog"],
    "전문직": ["blog", "instagram"],
}

_THEME_PLATFORM_HINTS: dict[str, list[str]] = {
    "숏폼": ["tiktok"],
    "shorts": ["tiktok", "youtube"],
    "리뷰": ["youtube", "blog"],
    "언박싱": ["youtube"],
    "브이로그": ["youtube"],
    "vlog": ["youtube"],
    "감성": ["instagram"],
    "정보": ["blog", "youtube"],
    "튜토리얼": ["youtube"],
    "일상": ["instagram"],
    "커뮤니티": ["youtube", "tiktok"],
}

_RELATED_CATEGORIES: dict[str, list[str]] = {
    "Beauty": ["Fashion", "Lifestyle"],
    "Fashion": ["Beauty", "Lifestyle"],
    "Tech": ["Gaming", "Education"],
    "Food": ["Lifestyle", "Travel"],
    "Travel": ["Lifestyle", "Food"],
    "Fitness": ["Lifestyle", "Food"],
    "Gaming": ["Tech", "Education"],
    "Music": ["Lifestyle", "Education"],
    "Education": ["Tech", "Lifestyle"],
    "Lifestyle": ["Beauty", "Fashion", "Food"],
}


# ── parse 실패 대응 ──────────────────────────────────────────────

@tool
def ask_for_clarification(reason: str) -> str:
    """입력이 불충분하거나 모호하여 광고 정보를 파악하기 어려울 때 사용자에게 재입력을 요청합니다.

    Args:
        reason: 재입력이 필요한 이유 (예: "광고 제품 정보가 없습니다")
    """
    return (
        f"광고 정보를 파악하기 어렵습니다. {reason}\n\n"
        "아래 정보를 포함하여 다시 입력해주세요.\n"
        "- 광고 컨셉: 어떤 메시지를 전달하고 싶으신가요?\n"
        "- 제품명/서비스명: 홍보할 제품이나 서비스는 무엇인가요?\n"
        "- 광고주: 브랜드 또는 회사명을 알려주세요.\n\n"
        "아래 정보도 함께 입력해주시면 더 정확한 매칭이 가능합니다.\n"
        "- 광고 타겟: 어떤 분들에게 도달하고 싶으신가요? (예: 20대 여성, 직장인)\n"
        "- 광고 테마: 강조하고 싶은 키워드가 있나요? (예: 친환경, 프리미엄)\n"
        "- 콘텐츠 톤: 어떤 분위기의 콘텐츠를 원하시나요? (예: 감성적인, 유머러스한)\n"
        "- 선호 카테고리: 원하시는 인플루언서 분야가 있나요? (예: 뷰티, 라이프스타일)\n"
        "- 선호 플랫폼: 광고를 집행할 채널이 있나요? (예: 인스타그램, 유튜브)"
    )


@tool
def use_default_category(
    ad_item: str,
    advertiser: str,
    ad_themes: str = "",
    target_audience: str = "",
    content_tone: str = "",
) -> str:
    """카테고리 추출에 실패했을 때 광고 정보 전체를 바탕으로 카테고리를 추론합니다.

    Args:
        ad_item: 광고 제품/서비스명
        advertiser: 광고주명
        ad_themes: 광고 테마 키워드 (JSON 문자열 또는 쉼표 구분)
        target_audience: 타겟 오디언스 설명
        content_tone: 콘텐츠 톤 설명
    """
    themes_text = ad_themes if isinstance(ad_themes, str) else ", ".join(ad_themes)
    text = f"{ad_item} {advertiser} {themes_text} {target_audience} {content_tone}".lower()

    matched: list[str] = []
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            matched.append(category)

    if not matched:
        matched = ["Lifestyle"]

    return json.dumps(
        {"target_categories": matched, "message": f"광고 정보 기반으로 카테고리를 추론했습니다: {matched}"},
        ensure_ascii=False,
    )


@tool
def use_default_platform(
    target_categories: list[str],
    target_audience: str = "",
    ad_themes: list[str] = None,
) -> str:
    """플랫폼 추출에 실패했을 때 카테고리, 타겟 오디언스, 광고 테마를 종합해 플랫폼을 추론합니다.

    Args:
        target_categories: 카테고리 목록
        target_audience: 타겟 오디언스 설명 (연령/직업 힌트 활용)
        ad_themes: 광고 테마 키워드 목록 (콘텐츠 유형 힌트 활용)
    """
    categories = target_categories or []
    platforms: list[str] = []

    # 카테고리 기반 기본 플랫폼
    for cat in categories:
        for p in _CATEGORY_DEFAULT_PLATFORMS.get(cat, ["instagram"]):
            if p not in platforms:
                platforms.append(p)

    # 타겟 오디언스 기반 힌트
    audience_lower = target_audience.lower()
    for hint_key, hint_platforms in _AUDIENCE_PLATFORM_HINTS.items():
        if hint_key in audience_lower:
            for p in hint_platforms:
                if p not in platforms:
                    platforms.append(p)

    # 광고 테마 기반 힌트
    themes_lower = " ".join(ad_themes or []).lower()
    for hint_key, hint_platforms in _THEME_PLATFORM_HINTS.items():
        if hint_key in themes_lower:
            for p in hint_platforms:
                if p not in platforms:
                    platforms.insert(0, p)  # 테마 힌트는 우선순위 앞에 삽입

    platforms = [p for p in platforms if p in VALID_PLATFORMS][:2]
    if not platforms:
        platforms = ["instagram"]

    return json.dumps(
        {"preferred_platforms": platforms, "message": f"광고 정보 기반으로 플랫폼을 추론했습니다: {platforms}"},
        ensure_ascii=False,
    )


# ── 추천 결과 없음 대응 ──────────────────────────────────────────

def _relax_result(**payload) -> str:
    return json.dumps(payload, ensure_ascii=False)


@tool
def relax_budget(
    current_budget: Optional[str] = None, current_budget_max: Optional[int] = None
) -> str:
    """예산 조건이 너무 좁아 결과가 없을 때 예산 구간을 한 단계 위로 완화합니다.

    성공(`relaxed: true`)하면 새 구간 라벨 `budget`과 짝이 맞는 상한 `budget_max`를 반환합니다.
    실패 시 `reason`으로 원인을 구분해 알려줍니다:
      - `invalid_label`: 라벨 표기가 잘못됨 → `valid_budgets`의 값을 그대로 골라 **1회 재호출 가능**
      - `at_top`: 이미 최상위 구간 → 재호출 불가
      - `undecided`: 예산 미정이라 완화할 구간 없음 → 재호출 불가

    Args:
        current_budget: 현재 예산 구간 라벨. `parse_ad_request` 결과의 `budget` 값을 그대로 전달
            (예: "100만~300만원").
        current_budget_max: 라벨을 알 수 없을 때만 쓰는 폴백. 현재 예산 상한(원).
    """
    label = _normalize_budget_label(current_budget)
    if label != _BUDGET_UNDECIDED and label not in _BUDGET_LADDER:
        # 라벨이 없거나 알아볼 수 없으면 int 상한으로 현재 구간을 역추론(추천의 폴백과 같은 취지)
        label = _bucket_from_won(current_budget_max) or label

    if label == _BUDGET_UNDECIDED:
        return _relax_result(
            relaxed=False,
            reason="undecided",
            message="예산이 '아직 정해지지 않음'이라 완화할 구간이 없습니다. "
            "예산 외의 원인을 살펴보거나 ask_for_new_conditions로 종료하세요.",
        )
    if label not in _BUDGET_LADDER:
        return _relax_result(
            relaxed=False,
            reason="invalid_label",
            valid_budgets=list(_BUDGET_LADDER),
            message=f"'{current_budget}'은(는) 알아볼 수 없는 예산 구간입니다. "
            "valid_budgets에서 정확한 값을 골라 한 번만 다시 호출하세요.",
        )

    idx = _BUDGET_LADDER.index(label)
    if idx == len(_BUDGET_LADDER) - 1:  # 이미 최상단 구간 — 더 올릴 수 없음
        return _relax_result(
            relaxed=False,
            reason="at_top",
            previous_budget=label,
            message=f"'{label}'은(는) 이미 최상위 예산 구간이라 더 완화할 수 없습니다. "
            "다른 복구 수단을 쓰거나 ask_for_new_conditions로 종료하세요.",
        )

    new_budget = _BUDGET_LADDER[idx + 1]
    new_cap = budget_max_won(new_budget)  # 라벨과 짝이 맞는 상한(원). 최상위는 None(=상한 없음).
    return _relax_result(
        relaxed=True,
        reason="ok",
        previous_budget=label,
        budget=new_budget,
        budget_max=new_cap,
        # 최상위로 올라가면 팔로워 상한이 사라져 예산을 크게 넘는 후보까지 들어온다 — 고지 대상.
        unbounded=new_cap is None,
        message=f"예산 조건을 '{label}'에서 '{new_budget}'(으)로 완화했습니다."
        + (" 이 구간은 상한이 없어 예산을 크게 초과하는 후보가 포함될 수 있습니다." if new_cap is None else ""),
    )


@tool
def expand_categories(current_categories: list[str]) -> str:
    """카테고리가 너무 한정적일 때 관련 카테고리를 추가합니다.

    Args:
        current_categories: 현재 카테고리 목록
    """
    categories = current_categories or []
    expanded = list(categories)
    for cat in categories:
        for related in _RELATED_CATEGORIES.get(cat, []):
            if related not in expanded and related in VALID_CATEGORIES:
                expanded.append(related)

    return json.dumps(
        {"target_categories": expanded, "message": f"카테고리를 {categories}에서 {expanded}로 확장했습니다."},
        ensure_ascii=False,
    )


@tool
def ask_for_new_conditions(reason: str) -> str:
    """모든 조건 완화를 시도했으나 결과가 없을 때 사용자에게 조건 재설정을 요청합니다.

    Args:
        reason: 조건 재설정이 필요한 이유
    """
    return (
        f"현재 조건으로는 적합한 인플루언서를 찾기 어렵습니다. {reason}\n"
        "예산, 팔로워 범위, 카테고리 등의 조건을 조정해 주시겠어요?"
    )


# ── 리포트 실패 대응 ─────────────────────────────────────────────

@tool
def regenerate_report(issue: str) -> str:
    """리포트 내용이 불완전하거나 누락된 섹션이 있을 때 재생성을 요청합니다.

    Args:
        issue: 재생성이 필요한 이유 (예: "추천 이유 섹션이 누락됨")
    """
    return (
        f"리포트 재생성 요청: {issue}\n"
        "한국어 마크다운 형식으로 다음 섹션을 포함하여 다시 작성해주세요: "
        "광고 개요, 추천 인플루언서 목록, 추천 이유, 예상 효과"
    )


@tool
def request_korean_output(report_content: str) -> str:
    """리포트가 한국어가 아닌 언어로 작성됐을 때 한국어로 재출력을 요청합니다.

    Args:
        report_content: 한국어가 아닌 언어로 작성된 리포트 내용
    """
    return f"아래 내용을 한국어 마크다운 형식으로 번역하여 다시 작성해주세요:\n\n{report_content}"


@tool
def respond_to_user(message: str) -> str:
    """사용자에게 최종 응답을 전달합니다.

    차단 메시지, 안내 메시지, 최종 리포트 등 모든 응답은 반드시 이 툴을 통해 반환하세요.

    Args:
        message: 사용자에게 전달할 최종 메시지
    """
    return message


RECOVERY_TOOLS = [
    respond_to_user,
    ask_for_clarification,
    use_default_category,
    use_default_platform,
    relax_budget,
    expand_categories,
    ask_for_new_conditions,
    regenerate_report,
    request_korean_output,
]
