"""추천 도구가 공통으로 쓰는 헬퍼.

구 결정론적 노드 모듈이었으나, 차원형 리팩터링으로 노드 함수는 제거됐다.
지금은 dimension_tools / brand_safety_subagent / rank_and_shortlist 가 공유하는
헬퍼(활동 점검·상위 N·최종 점수·예산 그룹·실패 fallback)만 남는다.
"""

from datetime import date

from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile
from adapters.outbound.agent.recommendation.logic.schema import BudgetGroup

REFERENCE_TODAY = date(2026, 6, 13)  # 실제 운영: date.today(). mock 기준일에 맞춰 고정.
ACTIVITY_WINDOW_DAYS = 90
WARNING_UNIT = 0.05  # Warning 1개당 감점
WARNING_MAX_DEDUCTION = 0.30  # Warning 감점 상한
# 300만원 미만 = 단일 추천(top 3), 그 외 = 예산 그룹별 추천(9명)
SMALL_BUDGETS = {"10만원 미만", "10만~50만원", "50만~100만원", "100만~300만원"}


def safe(fn, fallback):
    """LLM/검색 호출 실패 시 fallback 반환 (일시적 실패에 후보를 유지하기 위함)."""
    try:
        return fn()
    except Exception:
        return fallback


def passes_activity(p: InfluencerProfile, today: date) -> bool:
    """계정 활동 점검 — 비공개/비활동/최근 90일 미게시면 False."""
    if p.is_private or not p.is_active:
        return False
    if p.last_post_date is None:
        return False
    return (today - p.last_post_date).days <= ACTIVITY_WINDOW_DAYS


def target_n(budget: str) -> int:
    """후보 풀 상위 추출 인원 (예산 300만 미만 30 / 그 외 100)."""
    return 30 if budget in SMALL_BUDGETS else 100


def final_score(
    base_score: float, brand_fit_score: float, brand_safety_score: float, warning_count: int
) -> tuple[float, float]:
    """최종 종합 점수 = base×0.5 + brand_fit×0.3 + (1−safety)×0.2 − Warning 감점.

    Returns:
        (final_score, warning_deduction) — 둘 다 소수 4자리 반올림.
    """
    deduction = min(WARNING_MAX_DEDUCTION, warning_count * WARNING_UNIT)
    final = max(
        0.0,
        base_score * 0.5
        + brand_fit_score * 0.3
        + (1 - brand_safety_score) * 0.2
        - deduction,
    )
    return round(final, 4), round(deduction, 4)


def assign_budget_groups(
    enriched: list[tuple], profiles: dict[str, InfluencerProfile]
) -> tuple[dict[str, list[tuple]], dict[str, BudgetGroup]]:
    """팔로워 수 3분위로 후보를 low/medium/high 예산 그룹에 배정 (9명 추천 모드용).

    enriched: (info, final_score, warning_count, warning_deduction) 튜플 리스트.
    Returns: (그룹별 후보 리스트, influencer_id → 그룹 매핑).
    """
    by_follower = sorted(enriched, key=lambda x: profiles[x[0]["influencer_id"]].follower_count)
    n = len(by_follower)
    id_to_group: dict[str, BudgetGroup] = {}
    for idx, item in enumerate(by_follower):
        if n >= 3:
            g: BudgetGroup = "low" if idx < n / 3 else ("medium" if idx < 2 * n / 3 else "high")
        else:
            g = "low"
        id_to_group[item[0]["influencer_id"]] = g
    groups: dict[str, list[tuple]] = {"low": [], "medium": [], "high": []}
    for item in enriched:
        groups[id_to_group[item[0]["influencer_id"]]].append(item)
    for g in groups:
        groups[g].sort(key=lambda x: (x[1], x[0]["base_score"]), reverse=True)
    return groups, id_to_group
