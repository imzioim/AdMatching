"""Supervisor 예외 대응 툴.

파이프라인 각 단계에서 문제가 발생했을 때 Supervisor LLM이 상황에 맞게 선택하는 툴들.
- parse 실패 대응: ask_for_clarification (카테고리 폴백은 parse_ad_request 내부에서 자동 처리)
- 추천 결과 없음 대응: relax_budget, expand_categories, ask_for_new_conditions
  (팔로워 범위는 예산이 자동 결정하므로 relax_followers 없음)
"""

import json
import re
import unicodedata
from typing import Optional, get_args

from langchain_core.tools import tool

from adapters.outbound.agent.supervisor.parse_tools import VALID_CATEGORIES
from adapters.outbound.agent.recommendation.logic.schema import BudgetRange
from adapters.outbound.agent.recommendation.logic.scoring import (
    budget_max_won,
    normalize_budget_label,
)

# 예산 완화 사다리 — 추천이 실제로 쓰는 값이 구간 라벨이므로 라벨 단위로 한 칸씩 올린다.
# (int budget_max를 2배 하는 방식은 무의미했다: map_input이 라벨을 우선하므로 라벨이 그대로면
#  완화가 반영되지 않는다.) '아직 정해지지 않음'은 구간이 아니라 사다리에서 제외한다.
_BUDGET_UNDECIDED = "아직 정해지지 않음"
_BUDGET_LADDER: tuple[str, ...] = tuple(
    b for b in get_args(BudgetRange) if b != _BUDGET_UNDECIDED
)

# 사다리는 BudgetRange의 '선언 순서 = 예산 오름차순'이라는 암묵 규약에 의존한다. 규약이 깨진 채
# 배포되면 완화가 아니라 예산 필터 해제로 폭주하므로(상한 None = 무제한), import 시점에 못 박는다.
# 사다리 각 칸의 상한 금액. 예: [100_000, 500_000, ... , 10_000_000, None]
_LADDER_CAPS = [budget_max_won(b) for b in _BUDGET_LADDER]

# ① 금액표에 빠진 구간이 없나.
#    budget_max_won은 dict.get이라 **모르는 키에 None을 돌려준다.** BudgetRange에 구간을
#    추가하고 scoring._BUDGET_MAX_WON에 넣는 걸 잊으면 그 칸이 '상한 없음'으로 조용히 둔갑한다.
#    마지막('1000만원 이상')만 None이 정상이고, 나머지는 전부 금액이 있어야 한다.
assert _LADDER_CAPS[-1] is None and all(c is not None for c in _LADDER_CAPS[:-1]), (
    "BudgetRange와 scoring._BUDGET_MAX_WON의 키가 어긋났습니다. "
    "예산 구간을 추가·변경했다면 금액표도 함께 갱신하세요."
)

# ② 금액이 오름차순인가.
#    zip이 리스트를 한 칸 밀어 겹쳐 **인접 쌍**을 만든다: (100_000, 500_000), (500_000, 1_000_000)…
#    양끝을 자르는([:-2] / [1:-1]) 이유는 마지막 칸이 None이라서다 — int < None은 TypeError다.
assert all(a < b for a, b in zip(_LADDER_CAPS[:-2], _LADDER_CAPS[1:-1])), (
    "BudgetRange 선언 순서가 예산 오름차순이 아닙니다(완화 방향이 뒤집힙니다)."
)

# 라벨 정규화는 recommendation 쪽 공용 함수를 그대로 쓴다 — 여기와 map_input이 서로 다른
# 기준을 쓰면 같은 입력을 한쪽은 살리고 한쪽은 버린다(실제로 그런 비대칭이 있었다).
_normalize_budget_label = normalize_budget_label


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
        reason: 무엇이 부족한지, 어떤 정보를 더 입력해야 하는지 구체적으로 작성하세요.
            (예: "광고 제품 정보가 없습니다. 어떤 제품/서비스를 홍보하시는지 알려주세요.")
    """
    return (
        f"광고 정보를 파악하기 어렵습니다. {reason}\n\n"
        "광고 컨셉, 제품/서비스명, 광고주(브랜드명)를 포함해 다시 입력해주세요."
    )


# ── 추천 결과 없음 대응 ──────────────────────────────────────────

def _relax_result(**payload) -> str:
    return json.dumps(payload, ensure_ascii=False)


@tool
def relax_budget(current_budget: Optional[str] = None) -> str:
    """예산 조건이 너무 좁아 결과가 없을 때 예산 구간을 한 단계 위로 완화합니다.

    성공(`relaxed: true`)하면 새 구간 라벨 `budget`을 반환합니다. 그 값을
    `call_recommendation_agent`의 `budget` 인자로 넘겨 재호출하세요.
    실패 시 `reason`으로 원인을 구분해 알려줍니다:
      - `invalid_label`: 라벨 표기가 잘못됨 → `valid_budgets`의 값을 그대로 골라 **1회 재호출 가능**
      - `at_top`: 이미 최상위 구간 → 재호출 불가
      - `undecided`: 예산 미정이라 완화할 구간 없음 → 재호출 불가

    Args:
        current_budget: 현재 예산 구간 라벨. `parse_ad_request` 결과의 `budget` 값을 그대로 전달
            (예: "100만~300만원").
    """
    # 예산은 라벨 하나가 정본이다 — 상한 금액(원)은 주고받지 않는다. 라벨과 int를 함께
    # 나르면 둘이 어긋날 수 있고, 필요한 쪽이 라벨에서 구하면 그 여지가 없다.
    label = _normalize_budget_label(current_budget)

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
    # 상한(원)은 반환하지 않지만, '상한 없는 구간인가'는 고지해야 해서 여기서만 확인한다.
    new_cap = budget_max_won(new_budget)
    return _relax_result(
        relaxed=True,
        reason="ok",
        previous_budget=label,
        budget=new_budget,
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
    relax_budget,
    expand_categories,
    ask_for_new_conditions,
]
