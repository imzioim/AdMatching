from typing import Optional

from langgraph.prebuilt import create_react_agent

from adapters.outbound.agent.tools.search_tools import (
    create_search_by_category_tool,
    create_search_by_platform_tool,
    create_search_by_followers_tool,
)
from adapters.outbound.agent.tools.detail_tools import create_get_influencer_details_tool
from adapters.outbound.agent.tools.analysis_tools import create_calculate_match_score_tool
from adapters.outbound.agent.tools.neo4j_tools import NEO4J_TOOLS
from adapters.outbound.agent.tools.llamaindex_tools import LLAMAINDEX_TOOLS
from adapters.outbound.agent.prompts.agent_prompts import AGENT_SYSTEM_PROMPT
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


class AgentFactory:
    """LangGraph React Agent 팩토리"""

    @staticmethod
    def create_agent(
        provider: str,
        influencer_repo: InfluencerRepositoryPort,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        base_url: Optional[str] = None,
    ):
        """LangGraph React Agent 생성"""

        # 1. LLM 선택
        if provider == "ollama":
            from langchain_ollama import ChatOllama

            llm = ChatOllama(
                model=model or "GPT-OSS-20B",
                base_url=base_url or "http://localhost:11434",
                temperature=temperature,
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

        # 2. Tools 생성 (repository 주입)
        tools = [
            # 기존 SQLite 기반 Tools
            create_search_by_category_tool(influencer_repo),
            create_search_by_platform_tool(influencer_repo),
            create_search_by_followers_tool(influencer_repo),
            create_get_influencer_details_tool(influencer_repo),
            create_calculate_match_score_tool(influencer_repo),
            # Neo4j 기반 Tools (Knowledge Graph)
            *NEO4J_TOOLS,
            # LlamaIndex 기반 Tools (시맨틱 검색)
            *LLAMAINDEX_TOOLS,
        ]

        # 3. LangGraph React Agent 생성
        agent = create_react_agent(
            model=llm,
            tools=tools,
            prompt=AGENT_SYSTEM_PROMPT,
        )

        return agent
