"""Deep Agent 서비스.

`deepagents.create_deep_agent`로 만든 에이전트를 실행하고,
LangGraph state에서 messages / todos / files를 추출하여 DTO로 반환합니다.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, Iterator, List, Optional

from adapters.outbound.agent.agent_factory import AgentFactory
from adapters.outbound.agent.supervisor.supervisor_factory import SupervisorFactory
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort

if TYPE_CHECKING:
    from adapters.outbound.agent.recommendation.ports.repository_port import (
        RecommendationRepositoryPort,
    )


@dataclass
class AgentInput:
    """에이전트 입력 DTO."""

    # 필수
    ad_concept: str
    ad_item: str
    advertiser: str
    ad_goal: str = ""
    priority_factors: List[str] = field(default_factory=list)
    # 선택
    budget: str = ""  # 예산 구간 라벨(BudgetRange) — 추천 파이프라인이 쓰는 유일한 예산 값
    min_followers: Optional[int] = None
    max_followers: Optional[int] = None
    content_format: List[str] = field(default_factory=list)
    post_duration: str = ""
    exclude_types: List[str] = field(default_factory=list)
    # 광고주가 직접 지정한 경쟁사 브랜드명. '경쟁사 광고 이력' 제외를 고른 경우에만 의미가 있다.
    competitor_brands: List[str] = field(default_factory=list)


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
        recommendation_repo: Optional["RecommendationRepositoryPort"] = None,
    ):
        self.influencer_repo = influencer_repo
        self.recommendation_repo = recommendation_repo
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
                    recommendation_repo=self.recommendation_repo,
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

        # respond_to_user 툴 결과를 최종 답변으로 사용
        final_answer = ""
        for msg in reversed(messages):
            if (
                getattr(msg, "type", None) == "tool"
                and getattr(msg, "name", None) == "respond_to_user"
            ):
                content = msg.content
                final_answer = content if isinstance(content, str) else str(content)
                break

        # fallback: 마지막 일반 AI 메시지
        if not final_answer:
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

    def _build_campaign_context(self, agent_input: AgentInput):
        """UI 입력을 요청별 context로 포장한다 — supervisor 경로에서만 쓴다.

        LLM이 폼 선택값을 인자로 재타이핑하지 않게 하는 통로다(campaign_context 참고).
        supervisor를 안 쓰는 경로는 context_schema가 없으므로 None을 돌려준다.
        """
        if not self.use_supervisor:
            return None
        from adapters.outbound.agent.supervisor.campaign_context import CampaignContext

        return CampaignContext(
            ad_concept=agent_input.ad_concept,
            ad_item=agent_input.ad_item,
            advertiser=agent_input.advertiser,
            ad_goal=agent_input.ad_goal,
            priority_factors=tuple(agent_input.priority_factors or ()),
            budget=agent_input.budget,
            content_format=tuple(agent_input.content_format or ()),
            post_duration=agent_input.post_duration or "",
            exclude_types=tuple(agent_input.exclude_types or ()),
            competitor_brands=tuple(agent_input.competitor_brands or ()),
        )

    def _invoke_kwargs(self, agent_input: AgentInput) -> dict:
        """invoke/stream 공통 인자 — context는 supervisor 경로에서만 붙인다."""
        kwargs = {"config": self._build_invoke_config()}
        context = self._build_campaign_context(agent_input)
        if context is not None:
            kwargs["context"] = context
        return kwargs

    def run_matching(self, agent_input: AgentInput) -> AgentOutput:
        """에이전트 매칭 실행 (동기 batch)."""
        input_text = self._format_input(agent_input)
        try:
            result = self.agent.invoke(
                {"messages": [("user", input_text)]},
                **self._invoke_kwargs(agent_input),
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
            for namespace, mode, chunk in self.agent.stream(
                {"messages": [("user", input_text)]},
                **self._invoke_kwargs(agent_input),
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
        """에이전트 입력 포맷팅 — supervisor LLM이 **읽어야** 하는 값을 담는다.

        두 종류가 들어간다.
        - 자유 텍스트(컨셉·아이템·광고주): 1단계 입력 분류(공격·서비스 범위 외 판별)를
          하려면 사람이 쓴 문장을 실제로 봐야 한다.
        - 폼 선택값 일부(광고 목표·우선 고려 요소·제외 유형·예산): 복구 전략을 고르는
          판단 재료다 — 어떤 제외 유형을 덜어낼지 정하려면 목록을 봐야 한다.

        폼 선택값의 **정본은 요청별 context**이고(campaign_context 참고) 여기 적힌 건
        사본이다. 그래서 LLM이 이걸 보고 tool 인자로 옮겨 적으면 안 된다 — LLM을 지난
        값은 복사가 아니라 재생성이라 표기가 흔들리고(예산 라벨의 물결 한 글자), 그
        조건이 조용히 사라진다. 마지막 줄의 "옮겨 적지 마세요"가 그 방지선이다.
        """
        priority_str = ", ".join(agent_input.priority_factors) if agent_input.priority_factors else "없음"
        exclude_str = ", ".join(agent_input.exclude_types) if agent_input.exclude_types else "없음"
        follower_str = (
            f"{agent_input.min_followers:,} ~ {agent_input.max_followers:,}"
            if agent_input.min_followers and agent_input.max_followers
            else f"{agent_input.min_followers:,}+" if agent_input.min_followers
            else "상관없음"
        )
        return f"""## 필수 입력
광고 컨셉: {agent_input.ad_concept}
광고 제품/서비스: {agent_input.ad_item}
광고주: {agent_input.advertiser}
광고 목표: {agent_input.ad_goal}
우선 고려 요소: {priority_str}

## 참고 정보
선호 팔로워 규모: {follower_str} (참고용, 추천 에이전트에 직접 반영되지 않음)
제외할 인플루언서 유형: {exclude_str}
예산: {agent_input.budget}

※ 위 값들은 도구가 직접 읽습니다. 인자로 옮겨 적지 마세요."""
