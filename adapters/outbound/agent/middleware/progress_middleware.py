"""Deep Agent 진행 상황 스트리밍 미들웨어.

LangChain v1 ``AgentMiddleware`` 훅으로 tool 호출과 todo 갱신을 가로채,
LangGraph ``get_stream_writer``를 통해 커스텀 이벤트로 방출합니다.
프론트엔드는 ``agent.stream(stream_mode="custom")``으로 이 이벤트를 실시간 수신합니다.

메인 agent와 각 sub-agent 인스턴스에 동일 미들웨어를 부착하므로,
``agent_name`` 라벨로 어느 에이전트가 방출했는지 구분합니다.
스트리밍이 아닌 ``invoke`` 컨텍스트에서는 ``get_stream_writer``가 no-op이라 무해합니다.
"""

from typing import Any, Callable

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage
from langgraph.config import get_stream_writer

# tool_result observation 잘라낼 최대 길이 (배치 _extract_steps와 동일 기준)
_MAX_OBSERVATION = 500


class ProgressEmitterMiddleware(AgentMiddleware):
    """tool 호출·todo 갱신을 커스텀 스트림 이벤트로 방출하는 미들웨어.

    Attributes:
        agent_name: 이벤트 출처 라벨 ("main" 또는 sub-agent 이름).
    """

    def __init__(self, agent_name: str) -> None:
        """미들웨어를 초기화합니다.

        Args:
            agent_name: 이벤트 출처를 식별하는 라벨.
        """
        super().__init__()
        self.agent_name = agent_name

    @staticmethod
    def _emit(event: dict[str, Any]) -> None:
        """활성 스트림으로 이벤트를 방출합니다.

        스트리밍이 아닌 ``invoke`` 컨텍스트에서는 writer가 no-op이며,
        runnable 컨텍스트 밖(예: 단위 테스트)에서는 ``get_stream_writer``가
        ``RuntimeError``를 던지므로 흡수하여 안전하게 무시합니다.
        """
        try:
            writer = get_stream_writer()
        except RuntimeError:
            return
        if writer is not None:
            writer(event)

    def wrap_tool_call(
        self,
        request: Any,
        handler: Callable[[Any], Any],
    ) -> Any:
        """tool 실행 전후로 호출/결과 이벤트를 방출합니다.

        Args:
            request: ``ToolCallRequest`` (``tool_call``={name,args,id}, tool, state, runtime).
            handler: 실제 tool을 실행하고 ``ToolMessage``/``Command``를 반환하는 콜러블.

        Returns:
            ``handler``가 반환한 결과를 그대로 전달합니다.
        """
        tool_call = request.tool_call
        call_id = tool_call.get("id")
        self._emit(
            {
                "type": "tool_call",
                "agent": self.agent_name,
                "tool": tool_call.get("name", "unknown"),
                "id": call_id,
                "args": tool_call.get("args", {}),
            }
        )

        result = handler(request)

        observation = ""
        if isinstance(result, ToolMessage):
            content = result.content
            observation = (content if isinstance(content, str) else str(content))[:_MAX_OBSERVATION]
        self._emit(
            {
                "type": "tool_result",
                "agent": self.agent_name,
                "id": call_id,
                "observation": observation,
            }
        )
        return result

    def after_model(self, state: Any, runtime: Any) -> None:
        """모델 호출 후 메인 agent의 todo 목록을 방출합니다.

        planning 패널은 메인 agent todo 기준이므로 ``agent_name == "main"``일 때만
        방출합니다. sub-agent의 진행 상황은 ``wrap_tool_call`` 이벤트로 표시됩니다.

        Args:
            state: 현재 agent state (``todos`` 키 포함 가능).
            runtime: LangGraph 런타임 (미사용).

        Returns:
            state를 변경하지 않으므로 항상 ``None``.
        """
        if self.agent_name != "main":
            return None
        todos = state.get("todos") or []
        self._emit(
            {
                "type": "todos",
                "todos": [
                    {"content": t.get("content", ""), "status": t.get("status", "")}
                    for t in todos
                    if isinstance(t, dict)
                ],
            }
        )
        return None
