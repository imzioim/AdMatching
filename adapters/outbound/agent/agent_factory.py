from typing import Optional

from langchain.agents import create_agent

from adapters.outbound.agent.tools.search_tools import (
    create_search_by_category_tool,
    create_search_by_platform_tool,
    create_search_by_followers_tool,
)
from adapters.outbound.agent.tools.detail_tools import create_get_influencer_details_tool
from adapters.outbound.agent.tools.analysis_tools import create_calculate_match_score_tool
from adapters.outbound.agent.tools.neo4j_tools import NEO4J_TOOLS
from adapters.outbound.agent.tools.llamaindex_tools import LLAMAINDEX_TOOLS
from adapters.outbound.agent.tools.ad_history_tools import create_ad_history_tools
from adapters.outbound.agent.tools.reputation_tools import REPUTATION_TOOLS
from adapters.outbound.agent.prompts.agent_prompts import AGENT_SYSTEM_PROMPT
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from adapters.outbound.persistence.neo4j.ad_post_repository import AdPostRepository


class AgentFactory:
    """LangGraph React Agent 팩토리"""

    @staticmethod
    def create_agent(
        provider: str,
        influencer_repo: InfluencerRepositoryPort,
        ad_post_repo: Optional[AdPostRepository] = None,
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

        # 2. Tools 생성 (repository 주입)
        tools = [
            # Neo4j 기반 기본 검색 Tools (InfluencerRepositoryPort 경유)
            create_search_by_category_tool(influencer_repo),
            create_search_by_platform_tool(influencer_repo),
            create_search_by_followers_tool(influencer_repo),
            create_get_influencer_details_tool(influencer_repo),
            create_calculate_match_score_tool(influencer_repo),
            # Neo4j 기반 Tools (Knowledge Graph)
            *NEO4J_TOOLS,
            # LlamaIndex 기반 Tools (시맨틱 검색)
            *LLAMAINDEX_TOOLS,
            # 광고 이력 Tools (Instagram 스크래핑 데이터)
            *(create_ad_history_tools(ad_post_repo) if ad_post_repo else []),
            # 뉴스/화제성 Tools (DuckDuckGo 웹 검색)
            *REPUTATION_TOOLS,
        ]

        # 3. LangGraph React Agent 생성
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=AGENT_SYSTEM_PROMPT,
        )

        return agent
