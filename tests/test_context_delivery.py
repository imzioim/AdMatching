"""요청별 context가 그래프를 통과해 tool까지 도달하는지 — 라이브러리 능력 고정.

**우리 코드가 아니라 deepagents/LangGraph의 동작을 검증한다.** `test_vfs_handoff.py`와 같은
이유다 — 설계 하나가 통째로 이 동작에 걸려 있다.

배경
----
`d84b4f0`부터 광고주가 폼에 넣은 값(예산·제외 유형 등)은 사용자 메시지 평문이 아니라
`agent.invoke(..., context=CampaignContext(...))`로 전달된다. LLM이 값을 tool 인자로
재타이핑하면 표기가 흔들려 조건이 조용히 사라지기 때문이다(campaign_context 참고).

그 배선의 전제가 **"invoke의 context가 tool의 runtime까지 온다"** 인데, 기존 테스트는
`ToolRuntime`을 손으로 만들어 tool을 직접 부르므로 **그래프를 통과하는 구간을 아무도 안 본다.**
`supervisor_factory`의 `context_schema=CampaignContext`도 마찬가지로 미검증이라, 지워도
테스트가 잡지 못한다. 여기서 그 구간을 고정한다.

LLM은 Fake로 고정한다 — 확인하려는 건 모델의 판단이 아니라 전달 경로다.

deepagents 0.6.12 기준.
"""

from dataclasses import dataclass

import pytest
from deepagents import create_deep_agent
from langchain.tools import ToolRuntime
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from adapters.outbound.agent.supervisor.campaign_context import CampaignContext, resolve

_BUDGET = "100만~300만원"
_CONCEPT = "친환경 스킨케어 런칭"


class _FakeToolModel(FakeMessagesListChatModel):
    """미리 정해둔 응답을 순서대로 내놓는 가짜 모델.

    `bind_tools`를 덮어쓰는 이유는 `test_vfs_handoff.py`와 같다 — Fake 모델엔 구현이 없어
    LangChain이 tool을 붙일 때 NotImplementedError가 난다.
    """

    def bind_tools(self, *args, **kwargs):
        return self


def _build(declare_schema: bool):
    """context를 들여다보는 tool 하나를 붙인 deep agent를 만든다.

    declare_schema=False는 `context_schema`를 뺀 경우 — 선언이 무엇을 바꾸는지 대조용이다.
    """
    seen: dict = {}

    @tool
    def peek(runtime: ToolRuntime[CampaignContext]) -> str:
        """전달된 context를 그대로 기록한다."""
        seen["raw"] = getattr(runtime, "context", "NO_ATTR")
        seen["resolved"] = resolve(runtime)
        return "ok"

    model = _FakeToolModel(
        responses=[
            AIMessage(content="", tool_calls=[{"name": "peek", "args": {}, "id": "1"}]),
            AIMessage(content="끝"),
        ]
    )
    kwargs: dict = {"model": model, "tools": [peek], "system_prompt": "t"}
    if declare_schema:
        kwargs["context_schema"] = CampaignContext
    return create_deep_agent(**kwargs), seen


def _run(agent, context):
    return agent.invoke({"messages": [("user", "실행")]}, context=context)


class Testcontext가_tool까지_도달한다:
    """#14 배선의 전제 — 이게 깨지면 광고주 입력이 통째로 사라진다."""

    def test_invoke의_context를_tool이_그대로_받는다(self):
        agent, seen = _build(declare_schema=True)
        _run(agent, CampaignContext(ad_concept=_CONCEPT, budget=_BUDGET))
        assert seen["raw"] == CampaignContext(ad_concept=_CONCEPT, budget=_BUDGET)

    def test_resolve를_거쳐도_값이_유지된다(self):
        """tool이 실제로 쓰는 경로 — resolve가 빈 값으로 떨어뜨리지 않아야 한다."""
        agent, seen = _build(declare_schema=True)
        _run(agent, CampaignContext(ad_concept=_CONCEPT, budget=_BUDGET))
        campaign = seen["resolved"]
        assert campaign.budget == _BUDGET
        assert campaign.ad_concept == _CONCEPT

    def test_context를_안_넘기면_빈_값으로_떨어진다(self):
        """이 통로는 UI 경로의 최적화이지 필수 계약이 아니다 — 없다고 죽으면 안 된다."""
        agent, seen = _build(declare_schema=True)
        agent.invoke({"messages": [("user", "실행")]})
        assert seen["resolved"] == CampaignContext()
        assert seen["resolved"].budget is None


class Testcontext_schema_선언이_하는_일:
    """`supervisor_factory`의 `context_schema=CampaignContext`가 무엇을 바꾸는지 고정한다.

    지우면 이 클래스가 실패한다 — 선언이 아무도 안 보는 채로 사라지지 않게 하는 것이 목적이다.
    """

    def test_선언이_있으면_dict도_dataclass로_변환된다(self):
        agent, seen = _build(declare_schema=True)
        _run(agent, {"ad_concept": _CONCEPT, "budget": _BUDGET})
        assert isinstance(seen["raw"], CampaignContext)
        assert seen["resolved"].budget == _BUDGET

    def test_선언이_없으면_dict가_그대로_와서_resolve가_빈_값으로_막는다(self):
        """dict는 `.budget`으로 못 꺼낸다. 변환이 없으면 tool 안에서 AttributeError가 날 자리다."""
        agent, seen = _build(declare_schema=False)
        _run(agent, {"ad_concept": _CONCEPT, "budget": _BUDGET})
        assert not isinstance(seen["raw"], CampaignContext)
        assert seen["resolved"] == CampaignContext(), "resolve가 dict를 걸러야 한다"

    def test_supervisor가_실제로_그_선언을_달고_조립된다(self):
        """위 두 테스트는 자체 agent를 만들므로, 이것만이 `supervisor_factory`의 선언을 본다.

        지우면 여기서 잡힌다. LLM은 안 부르고 조립만 확인한다(주소가 죽어 있어도 된다).
        """
        from adapters.outbound.agent.supervisor.supervisor_factory import SupervisorFactory

        agent = SupervisorFactory.create_supervisor(
            provider="ollama", model="dummy", base_url="http://localhost:1"
        )
        assert getattr(agent, "context_schema", None) is CampaignContext

    # pydantic이 '기대 타입과 다르다'는 경고를 내지만 **막지는 않는다** — 그 사실 자체가
    # 이 테스트의 요지라, 경고는 소음으로 보고 끈다.
    @pytest.mark.filterwarnings("ignore::UserWarning")
    @pytest.mark.parametrize("bad", ["문자열", 123, ["리스트"]])
    def test_변환할_수_없는_값은_선언이_있어도_통과한다(self, bad):
        """선언은 **검증 장치가 아니다.** 실제 방어는 resolve의 isinstance가 한다.

        이걸 고정해 두는 이유: `context_schema`를 타입 검증으로 오해하고 resolve의 가드를
        걷어내면, 못 믿을 값이 그대로 tool 본문까지 흘러간다.
        """
        agent, seen = _build(declare_schema=True)
        _run(agent, bad)
        assert seen["raw"] == bad, "선언이 막아주지 않는다"
        assert seen["resolved"] == CampaignContext(), "resolve가 대신 막는다"
