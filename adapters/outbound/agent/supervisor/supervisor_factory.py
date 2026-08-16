"""Supervisor Agent 팩토리.

Planner → Recommendation Agent → Report Agent 순서로 실행하는
Supervisor deepagent를 생성합니다.
"""

from typing import TYPE_CHECKING, Optional

from deepagents import create_deep_agent

from adapters.outbound.agent.supervisor.campaign_context import CampaignContext
from adapters.outbound.agent.supervisor.parse_tools import create_parse_ad_request_tool
from adapters.outbound.agent.supervisor.recommendation_tool import create_call_recommendation_tool
from adapters.outbound.agent.supervisor.mock.report_mock import call_report_agent
from adapters.outbound.agent.supervisor.recovery_tools import RECOVERY_TOOLS
from adapters.outbound.agent.supervisor.supervisor_prompts import SUPERVISOR_SYSTEM_PROMPT
from adapters.outbound.agent.middleware.progress_middleware import ProgressEmitterMiddleware

if TYPE_CHECKING:
    from adapters.outbound.agent.recommendation.ports.repository_port import (
        RecommendationRepositoryPort,
    )


class SupervisorFactory:

    @staticmethod
    def create_supervisor(
        provider: str,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        base_url: Optional[str] = None,
        recommendation_repo: Optional["RecommendationRepositoryPort"] = None,
    ):
        if provider == "ollama":
            from langchain_ollama import ChatOllama
            llm = ChatOllama(
                model=model or "GPT-OSS-20B",
                base_url=base_url or "http://localhost:11434",
                temperature=temperature,
                num_ctx=8192,
            )
        elif provider == "openai":
            from langchain_openai import ChatOpenAI
            llm = ChatOpenAI(
                api_key=api_key,
                model=model or "gpt-4-turbo-preview",
                temperature=temperature,
            )
        elif provider == "anthropic":
            from langchain_anthropic import ChatAnthropic
            llm = ChatAnthropic(
                api_key=api_key,
                model=model or "claude-sonnet-4-20250514",
                temperature=temperature,
            )
        else:
            raise ValueError(f"지원하지 않는 LLM 프로바이더: {provider}")

        parse_ad_request = create_parse_ad_request_tool(llm)

        # 추천 툴: repo가 주입되면 실제 추천(run_recommendation)을 호출하고,
        # 없으면 mock으로 폴백한다(기존 동작·테스트 보존).
        if recommendation_repo is not None:
            call_recommendation_agent = create_call_recommendation_tool(recommendation_repo)
        else:
            from adapters.outbound.agent.supervisor.mock.recommendation_mock import (
                call_recommendation_agent,
            )

        tools = [
            parse_ad_request,
            call_recommendation_agent,
            call_report_agent,
            *RECOVERY_TOOLS,
        ]

        agent = create_deep_agent(
            model=llm,
            tools=tools,
            system_prompt=SUPERVISOR_SYSTEM_PROMPT,
            middleware=[ProgressEmitterMiddleware("supervisor")],
            # UI 입력을 요청별 context로 받는다 — LLM이 값을 재타이핑하지 않게(campaign_context 참고)
            context_schema=CampaignContext,
        )

        return agent
