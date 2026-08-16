"""UI 폼이 채운 값을 supervisor LLM을 거치지 않고 tool에 직접 전달하는 통로.

왜 필요한가
-----------
종전에는 UI 선택값(예산 구간·우선 고려 요소·제외 유형 등)을 사용자 메시지 **평문**에
`## 구조화 입력` 블록으로 적어 보냈다. 그러면 supervisor LLM이 그 텍스트를 읽고
`parse_ad_request(budget="10만~50만원", ...)` 처럼 **인자로 다시 타이핑**해야 한다.
LLM을 지난 값은 복사되는 게 아니라 **재생성**되므로 여기서 표기가 흔들릴 수 있다 —
물결 한 글자(`~`→`∼`)만 달라져도 예산 라벨이 무효가 되고, 그러면 '아직 정해지지 않음'
(상한 없음)으로 떨어져 **예산 조건이 통째로 사라진다**. 크래시가 없어 더 안 보인다.

드롭다운에서 고른 값이 LLM 생성을 거칠 이유가 없다. LangGraph의 요청별 context로
tool에 직접 넣어, 재타이핑 자체를 없앤다.

무엇이 여기 들어가고 무엇이 안 들어가나
--------------------------------------
- **여기(context)**: 광고주가 폼에서 고르거나 입력한 값 그대로. LLM 해석이 필요 없다.
- **여전히 LLM 인자**: `parse_ad_request`가 자유 텍스트에서 뽑아낸 값(카테고리·플랫폼·
  타겟 오디언스 등)과, 복구 도구가 바꿔야 하는 값(완화된 예산 라벨·축소한 제외 유형).
  이들은 LLM의 판단 결과라 context에 미리 넣을 수 없다.

사용자 메시지에는 자유 텍스트만 남긴다 — supervisor가 1단계 입력 분류(공격/범위 외)를
하려면 사람이 쓴 내용을 읽어야 하기 때문이다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class CampaignContext:
    """요청 1건의 UI 입력. `agent.invoke(..., context=...)`로 전달된다.

    tuple을 쓰는 이유: frozen dataclass라도 list 필드는 내용이 바뀔 수 있어, 여러 tool이
    같은 객체를 읽는 동안 조용히 변형될 여지를 없앤다.
    """

    ad_concept: str = ""
    ad_item: str = ""
    advertiser: str = ""
    ad_goal: str = ""
    priority_factors: tuple[str, ...] = ()
    budget: Optional[str] = None
    budget_max: Optional[int] = None
    content_format: tuple[str, ...] = ()
    post_duration: str = ""
    exclude_types: tuple[str, ...] = ()
    competitor_brands: tuple[str, ...] = ()


# context 미주입 시 쓰는 빈 값 — tool이 `runtime.context`를 무조건 믿지 않도록.
# (mock 단독 호출·테스트·supervisor 밖 경로에서 None이 올 수 있다)
_EMPTY = CampaignContext()


def resolve(runtime) -> CampaignContext:
    """runtime에서 CampaignContext를 꺼낸다. 없으면 빈 값으로 떨어진다.

    context가 없다고 크래시내지 않는 이유: 이 통로는 UI 경로의 최적화이지 필수 계약이
    아니다. 빠지면 값이 비는 것으로 드러나야지, 파이프라인이 죽으면 안 된다.
    """
    context = getattr(runtime, "context", None)
    return context if isinstance(context, CampaignContext) else _EMPTY
