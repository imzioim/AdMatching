"""Deep Agent 서비스.

`deepagents.create_deep_agent`로 만든 에이전트를 실행하고,
LangGraph state에서 messages / todos / files를 추출하여 DTO로 반환합니다.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional

from adapters.outbound.agent.agent_factory import AgentFactory
from adapters.outbound.agent.supervisor.supervisor_factory import SupervisorFactory
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


@dataclass
class AgentInput:
    """에이전트 입력 DTO."""

    ad_concept: str
    ad_item: str
    advertiser: str
    ad_goal: str = ""
    priority_factors: List[str] = field(default_factory=list)
    budget_max: Optional[int] = None
    min_followers: Optional[int] = None
    max_followers: Optional[int] = None


@dataclass
class AgentOutput:
    """에이전트 출력 DTO.

    Deep Agent 전환으로 `todos`와 `files` 필드가 추가되었습니다.
    """

    final_answer: str
    intermediate_steps: List[Dict[str, Any]] = field(default_factory=list)
    success: bool = True
    error: Optional[str] = None
    # Deep Agent state
    todos: List[Dict[str, str]] = field(default_factory=list)
    """write_todos 도구로 작성된 작업 목록. 각 항목: {content, status}."""
    files: Dict[str, str] = field(default_factory=dict)
    """VFS 산출물. {파일경로: 파일내용} 매핑."""


class AgentService:
    """Deep Agent 서비스.

    매 실행마다 새 LangGraph state를 생성하므로 VFS는 세션별로 격리됩니다.
    """

    def __init__(
        self,
        influencer_repo: InfluencerRepositoryPort,
        provider: str,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        langfuse_enabled: bool = False,
        use_supervisor: bool = True,
    ):
        self.influencer_repo = influencer_repo
        self.provider = provider
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.langfuse_enabled = langfuse_enabled
        self.use_supervisor = use_supervisor
        self._agent = None
        self._langfuse_handler = None

    @property
    def langfuse_handler(self):
        """Langfuse CallbackHandler 싱글턴.

        ``langfuse_enabled=True``일 때만 임포트/생성한다. v4 CallbackHandler는
        ``LANGFUSE_PUBLIC_KEY``/``LANGFUSE_SECRET_KEY``/``LANGFUSE_HOST``를 ``os.environ``
        에서만 읽으므로, Container에서 setdefault로 미리 주입해 두어야 한다.
        """
        if not self.langfuse_enabled:
            return None
        if self._langfuse_handler is None:
            from langfuse.langchain import CallbackHandler  # 지연 임포트

            self._langfuse_handler = CallbackHandler()
        return self._langfuse_handler

    @property
    def agent(self):
        if self._agent is None:
            if self.use_supervisor:
                self._agent = SupervisorFactory.create_supervisor(
                    provider=self.provider,
                    api_key=self.api_key,
                    model=self.model,
                    base_url=self.base_url,
                )
            else:
                self._agent = AgentFactory.create_agent(
                    provider=self.provider,
                    influencer_repo=self.influencer_repo,
                    api_key=self.api_key,
                    model=self.model,
                    base_url=self.base_url,
                )
        return self._agent

    def _build_invoke_config(self) -> Dict[str, Any]:
        """invoke/stream 공용 RunnableConfig.

        Deep Agent 패턴: 메인 + sub-agent 모두 동일 RunnableConfig를 상속받음.
        단일 callback 주입으로 sub-agent의 LLM/도구 호출까지 langfuse 단일 trace의
        child span으로 집계됨.
        """
        config: Dict[str, Any] = {"recursion_limit": 100}
        if (handler := self.langfuse_handler) is not None:
            config["callbacks"] = [handler]
        return config

    def _build_output(self, state: Dict[str, Any]) -> AgentOutput:
        """LangGraph 최종 state에서 AgentOutput을 구성."""
        messages = state.get("messages", []) or []
        todos = state.get("todos", []) or []
        raw_files = state.get("files", {}) or {}

        # FileData TypedDict → plain str 변환
        files: Dict[str, str] = {}
        for path, data in raw_files.items():
            if isinstance(data, dict):
                files[path] = data.get("content", "")
            else:
                files[path] = str(data)

        # 메인 agent의 tool_calls + sub-agent 호출(task)을 단일 흐름으로 정리
        cleaned_steps = self._extract_steps(messages)

        # 마지막 일반 AI 메시지를 최종 답변으로 사용
        final_answer = ""
        for msg in reversed(messages):
            if (
                getattr(msg, "type", None) == "ai"
                and msg.content
                and not getattr(msg, "tool_calls", None)
            ):
                final_answer = msg.content if isinstance(msg.content, str) else str(msg.content)
                break

        # 최종 답변이 비어 있고 /recommendation.md가 있으면 그것을 답변으로 사용
        if not final_answer and "/recommendation.md" in files:
            final_answer = files["/recommendation.md"]

        return AgentOutput(
            final_answer=final_answer,
            intermediate_steps=cleaned_steps,
            success=True,
            todos=[
                {"content": t.get("content", ""), "status": t.get("status", "")}
                for t in todos
                if isinstance(t, dict)
            ],
            files=files,
        )

    def run_matching(self, agent_input: AgentInput) -> AgentOutput:
        """에이전트 매칭 실행 (동기 batch)."""
        input_text = self._format_input(agent_input)
        try:
            result = self.agent.invoke(
                {"messages": [("user", input_text)]},
                config=self._build_invoke_config(),
            )
            return self._build_output(result)
        except Exception as e:
            return AgentOutput(
                final_answer="",
                intermediate_steps=[],
                success=False,
                error=str(e),
            )

    def run_matching_stream(self, agent_input: AgentInput) -> Iterator[Dict[str, Any]]:
        """에이전트 매칭 실행 (실시간 스트리밍).

        ProgressEmitterMiddleware가 ``stream_mode="custom"``으로 방출한 tool 호출/todo
        이벤트를 그대로 전달하고, 종료 시 최종 ``AgentOutput``을 ``final`` 이벤트로 yield한다.

        Args:
            agent_input: 광고 정보 입력 DTO.

        Yields:
            진행 이벤트 dict. ``type``별 형태:
              - ``tool_call``  : {type, agent, tool, id, args}
              - ``tool_result``: {type, agent, id, observation}
              - ``todos``      : {type, todos: [{content, status}, ...]}
              - ``final``      : {type, output: AgentOutput}
              - ``error``      : {type, error: str}
        """
        input_text = self._format_input(agent_input)
        last_state: Dict[str, Any] = {}
        try:
            # subgraphs=True: sub-agent(task 서브그래프)가 방출한 custom 이벤트는
            # 루트 스트림으로 자동 전파되지 않으므로 반드시 필요. 각 항목은
            # (namespace, mode, chunk) 3-튜플이며, 루트 state는 namespace == () 에서만 잡는다.
            for namespace, mode, chunk in self.agent.stream(
                {"messages": [("user", input_text)]},
                config=self._build_invoke_config(),
                stream_mode=["custom", "values"],
                subgraphs=True,
            ):
                if mode == "custom":
                    yield chunk
                elif mode == "values" and not namespace:
                    last_state = chunk

            yield {"type": "final", "output": self._build_output(last_state)}
        except Exception as e:
            yield {"type": "error", "error": str(e)}

    @staticmethod
    def _extract_steps(messages: List[Any]) -> List[Dict[str, Any]]:
        """메시지 스트림에서 tool_call → tool_result 쌍을 추출."""
        steps: List[Dict[str, Any]] = []
        for i, msg in enumerate(messages):
            tool_calls = getattr(msg, "tool_calls", None)
            if not tool_calls:
                continue
            for tc in tool_calls:
                tool_name = tc.get("name", "unknown")
                tool_input = tc.get("args", {})
                # 해당 tool_call_id의 결과 찾기
                observation = ""
                tc_id = tc.get("id")
                for j in range(i + 1, len(messages)):
                    next_msg = messages[j]
                    if getattr(next_msg, "type", None) == "tool" and (
                        getattr(next_msg, "tool_call_id", None) == tc_id
                        or getattr(next_msg, "name", None) == tool_name
                    ):
                        content = next_msg.content
                        observation = (content if isinstance(content, str) else str(content))[:500]
                        break
                steps.append(
                    {
                        "tool": tool_name,
                        "tool_input": tool_input,
                        "observation": observation,
                    }
                )
        return steps

    def _format_input(self, agent_input: AgentInput) -> str:
        """에이전트 입력 포맷팅."""
        priority_str = ", ".join(agent_input.priority_factors) if agent_input.priority_factors else "없음"
        budget_str = f"{agent_input.budget_max:,}원 이하" if agent_input.budget_max else "제한 없음"
        follower_str = (
            f"{agent_input.min_followers:,} ~ {agent_input.max_followers:,}"
            if agent_input.min_followers and agent_input.max_followers
            else f"{agent_input.min_followers:,}+" if agent_input.min_followers
            else "상관없음"
        )
        return f"""다음 광고에 적합한 인플루언서를 찾아 추천해주세요.

광고 컨셉: {agent_input.ad_concept}
광고 제품/서비스: {agent_input.ad_item}
광고주: {agent_input.advertiser}
광고 목표: {agent_input.ad_goal}
우선 고려 요소: {priority_str}
예산: {budget_str}
선호 팔로워 규모: {follower_str}

지시:
1. parse_ad_request 툴로 카테고리/플랫폼을 먼저 추출하세요.
2. call_recommendation_agent 툴로 추천 결과를 받으세요.
3. call_report_agent 툴로 최종 리포트를 생성하세요.
4. 리포트를 한국어 마크다운으로 사용자에게 반환하세요."""
