"""같은 그래프의 tool끼리 VFS로 벌크를 주고받을 수 있는지 — 라이브러리 능력 고정.

**우리 코드가 아니라 deepagents의 동작을 검증한다.** 보통 라이브러리는 테스트하지 않지만,
설계 결정 하나가 통째로 이 동작에 걸려 있어서 고정해 둔다(이슈 #17).

배경
----
지금 추천 결과는 `supervisor의 tool 반환값 → LLM 컨텍스트 → 리포트 tool 인자`로 흐른다.
4.5KB JSON을 supervisor LLM이 **읽고 다시 타이핑**하는 구조라, 느리고 값이 뭉개질 수 있으며
Ollama 기본 `num_ctx=8192`를 압박한다.

대안은 같은 그래프의 tool끼리 VFS로 직접 주고받고 LLM에는 요약 한 줄만 보내는 것이다.
추천 파이프라인 **내부는 이미 이 방식**이지만, supervisor 레벨에서도 되는지가 전제였다.
특히 추천 tool 안에서 `run_recommendation`이 **별도 그래프를 invoke**하므로, 중첩 실행이
끝난 뒤에도 바깥 그래프의 VFS에 쓸 수 있어야 성립한다.

LLM은 Fake로 고정한다. 확인하려는 건 "LLM이 이 방식을 잘 쓰는가"가 아니라 "중첩 실행이
끼어도 핸드오프가 기술적으로 되는가"라, 모델 판단이 끼면 오히려 측정이 흔들린다.

deepagents 0.6.12 기준. 업그레이드로 깨지면 이슈 #17의 대안이 무효가 되므로 여기서 잡는다.
"""

import json

import pytest
from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

# 30건 × 200자 — "요약 한 줄"과 자릿수가 확실히 갈리도록 충분히 크게 잡는다.
_ROWS = 30
_BLOB = "x" * 200
_VFS_PATH = "/bulk.json"
_SUMMARY = f"완료 → {_VFS_PATH} ({_ROWS}건)"


class _FakeToolModel(FakeMessagesListChatModel):
    """미리 정해둔 응답을 순서대로 내놓는 가짜 모델.

    `bind_tools`를 덮어쓰는 이유: LangChain이 tool을 붙일 때 이걸 호출하는데
    Fake 모델엔 구현이 없어 NotImplementedError가 난다. 자기 자신만 돌려주면 된다.
    """

    def bind_tools(self, *args, **kwargs):
        return self


def _bulk_payload() -> str:
    return json.dumps({"rows": [{"id": i, "blob": _BLOB} for i in range(_ROWS)]}, ensure_ascii=False)


def _build(nested: bool, middleware: list | None = None) -> tuple:
    """추천 역할 / 리포트 역할 tool 두 개를 붙인 deep agent를 만든다.

    nested=True면 쓰기 직전에 별도 그래프를 invoke한다 — run_recommendation 재현.
    middleware를 주면 supervisor와 같은 조립 방식이 된다.
    """
    seen: dict = {}

    @tool
    def make_data() -> str:
        """무거운 결과를 만들어 VFS에 저장한다(추천 역할)."""
        payload = _bulk_payload()
        seen["written"] = len(payload)
        if nested:
            inner = create_deep_agent(
                model=_FakeToolModel(responses=[AIMessage(content="inner")]), tools=[]
            )
            inner.invoke({"messages": [("user", "go")]})
        StateBackend().write(_VFS_PATH, payload)
        return _SUMMARY  # LLM엔 이 한 줄만

    @tool
    def read_data() -> str:
        """앞 도구가 만든 결과를 VFS에서 직접 읽는다(리포트 역할)."""
        result = StateBackend().read(_VFS_PATH, offset=0, limit=1_000_000)
        seen["error"] = result.error
        seen["read"] = len(result.file_data["content"]) if result.file_data else 0
        return f"읽음 {seen['read']}자"

    model = _FakeToolModel(
        responses=[
            AIMessage(content="", tool_calls=[{"name": "make_data", "args": {}, "id": "1"}]),
            AIMessage(content="", tool_calls=[{"name": "read_data", "args": {}, "id": "2"}]),
            AIMessage(content="끝"),
        ]
    )
    kwargs: dict = {"model": model, "tools": [make_data, read_data]}
    if middleware is not None:
        kwargs["middleware"] = middleware
    return create_deep_agent(**kwargs), seen


def _message_chars(state: dict) -> int:
    """LLM이 실제로 주고받은 메시지의 총 글자 수."""
    total = 0
    for message in state["messages"]:
        content = message.content if isinstance(message.content, str) else str(message.content)
        total += len(content)
    return total


@pytest.fixture(params=[False, True], ids=["단순", "중첩실행"])
def run(request) -> tuple:
    agent, seen = _build(nested=request.param)
    return agent.invoke({"messages": [("user", "실행")]}), seen


class TestVFS핸드오프:
    def test_뒤_tool이_앞_tool의_벌크를_그대로_받는다(self, run):
        """중첩 그래프 실행이 끼어도 성립해야 한다 — run_recommendation이 그렇게 동작한다."""
        _, seen = run
        assert not seen["error"], "VFS 읽기 실패"
        assert seen["read"] == seen["written"] > 1_000

    def test_그_벌크가_LLM_메시지에는_실리지_않는다(self, run):
        """이 테스트의 존재 이유 — 데이터가 LLM을 거치지 않고 이동한다."""
        state, seen = run
        chars = _message_chars(state)
        assert chars < 100, f"LLM 메시지가 {chars}자 — 벌크가 새어 들어갔는지 확인할 것"
        assert chars < seen["written"] / 50  # 6,720자 대비 두 자릿수 이상 작다

    def test_LLM은_파일명과_건수만_본다(self, run):
        """요약 한 줄에 다음 tool이 찾아갈 경로가 들어 있으면 충분하다."""
        state, _ = run
        joined = " ".join(
            m.content for m in state["messages"] if isinstance(m.content, str)
        )
        assert _VFS_PATH in joined
        assert _BLOB not in joined, "벌크 본문이 메시지에 실렸다"


class TestSupervisor와_같은_조립에서도_동작한다:
    """supervisor는 `middleware=[...]`를 넘겨 조립한다(`supervisor_factory.py`).

    커스텀 미들웨어를 주면 기본 미들웨어를 **대체**할 수도 있다 — 그러면 VFS가 사라져
    위 테스트가 통과해도 정작 supervisor에서는 못 쓴다. 그 차이를 여기서 잡는다.
    미들웨어를 더 붙이다 깨지면 조용히 넘어가지 않도록.
    """

    def test_커스텀_미들웨어를_넘겨도_VFS가_살아_있다(self):
        from adapters.outbound.agent.middleware.progress_middleware import (
            ProgressEmitterMiddleware,
        )

        agent, seen = _build(nested=True, middleware=[ProgressEmitterMiddleware("supervisor")])
        agent.invoke({"messages": [("user", "실행")]})

        assert not seen["error"], "커스텀 미들웨어가 기본 미들웨어(VFS)를 대체했는지 확인할 것"
        assert seen["read"] == seen["written"] > 1_000
