from dataclasses import dataclass, field
from typing import List, Optional, Any, Dict

from adapters.outbound.agent.agent_factory import AgentFactory
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


@dataclass
class AgentInput:
    """에이전트 입력 DTO"""

    ad_concept: str
    ad_item: str
    advertiser: str


@dataclass
class AgentOutput:
    """에이전트 출력 DTO"""

    final_answer: str
    intermediate_steps: List[Dict[str, Any]] = field(default_factory=list)
    success: bool = True
    error: Optional[str] = None


class AgentService:
    """LangGraph React Agent 서비스"""

    def __init__(
        self,
        influencer_repo: InfluencerRepositoryPort,
        provider: str,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.influencer_repo = influencer_repo
        self.provider = provider
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self._agent = None

    @property
    def agent(self):
        # ad_post_repo를 전달하지 않으므로 광고 이력 도구(get_ad_history, get_ad_brand_summary)는 비활성화됨
        if self._agent is None:
            self._agent = AgentFactory.create_agent(
                provider=self.provider,
                influencer_repo=self.influencer_repo,
                api_key=self.api_key,
                model=self.model,
                base_url=self.base_url,
            )
        return self._agent
    def run_matching(self, agent_input: AgentInput) -> AgentOutput:
        """에이전트 매칭 실행"""
        input_text = self._format_input(agent_input)

        try:
            result = self.agent.invoke(
                {"messages": [("user", input_text)]}
            )

            # LangGraph 결과에서 메시지 추출
            messages = result.get("messages", [])

            # 중간 단계 (tool calls) 추출
            steps = []
            final_answer = ""

            for msg in messages:
                # ToolMessage: tool call 결과
                if hasattr(msg, "type") and msg.type == "tool":
                    steps.append({
                        "tool": msg.name,
                        "tool_input": {},
                        "observation": str(msg.content)[:500],
                    })
                # AIMessage with tool_calls: tool 호출 요청
                elif hasattr(msg, "tool_calls") and msg.tool_calls:
                    for tc in msg.tool_calls:
                        # tool_input을 steps에 추가 (다음 ToolMessage와 매칭)
                        if steps and steps[-1]["tool"] == tc.get("name", ""):
                            steps[-1]["tool_input"] = tc.get("args", {})
                        else:
                            steps.append({
                                "tool": tc.get("name", "unknown"),
                                "tool_input": tc.get("args", {}),
                                "observation": "",
                            })

            # 마지막 AI 메시지가 최종 답변
            for msg in reversed(messages):
                if hasattr(msg, "type") and msg.type == "ai" and msg.content and not getattr(msg, "tool_calls", None):
                    final_answer = msg.content
                    break

            # steps를 tool_input 기준으로 재구성
            cleaned_steps = []
            i = 0
            while i < len(messages):
                msg = messages[i]
                if hasattr(msg, "tool_calls") and msg.tool_calls:
                    for tc in msg.tool_calls:
                        tool_name = tc.get("name", "unknown")
                        tool_input = tc.get("args", {})
                        # 다음 메시지에서 해당 tool의 결과 찾기
                        observation = ""
                        for j in range(i + 1, len(messages)):
                            next_msg = messages[j]
                            if hasattr(next_msg, "type") and next_msg.type == "tool" and next_msg.name == tool_name:
                                observation = str(next_msg.content)[:500]
                                break
                        cleaned_steps.append({
                            "tool": tool_name,
                            "tool_input": tool_input,
                            "observation": observation,
                        })
                i += 1

            return AgentOutput(
                final_answer=final_answer,
                intermediate_steps=cleaned_steps,
                success=True,
            )
        except Exception as e:
            return AgentOutput(
                final_answer="",
                intermediate_steps=[],
                success=False,
                error=str(e),
            )

    def _format_input(self, agent_input: AgentInput) -> str:
        """에이전트 입력 포맷팅"""
        return f"""다음 광고에 적합한 인플루언서를 찾아 추천해주세요.

광고 컨셉: {agent_input.ad_concept}
광고 아이템: {agent_input.ad_item}
광고주: {agent_input.advertiser}

데이터베이스에서 적합한 인플루언서를 검색하고, 매칭 점수를 계산하여 상위 5명을 추천해주세요.
각 추천에 대해 구체적인 추천 이유를 포함해주세요."""
