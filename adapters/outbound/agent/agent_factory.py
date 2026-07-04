"""Deep Agent 팩토리.

LangChain `deepagents.create_deep_agent`를 사용하여:
- Planning Tool (`write_todos`)
- Sub-agents 3종 (search/detail/scoring)
- Virtual File System (`read_file`, `write_file`, `edit_file`, `ls`)
3요소를 모두 활성화합니다.

이전 React Agent(`langchain.agents.create_agent`)를 대체합니다.
"""

from typing import Optional

from deepagents import create_deep_agent, SubAgent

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
from adapters.outbound.agent.prompts.subagent_prompts import (
    SEARCH_SUBAGENT_PROMPT,
    DETAIL_SUBAGENT_PROMPT,
    SCORING_SUBAGENT_PROMPT,
)
from adapters.outbound.agent.middleware.progress_middleware import ProgressEmitterMiddleware
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from adapters.outbound.persistence.neo4j.ad_post_repository import AdPostRepository


class AgentFactory:
    """Deep Agent 팩토리.

    `create_deep_agent`는 메인 agent + 3개 sub-agent를 단일 LangGraph로 컴파일합니다.
    핵심 5개 도구는 sub-agent에만 노출되고, 메인은 보조 도구(Neo4j KG / LlamaIndex 등)와
    `task` 도구를 통해서만 핵심 기능에 접근합니다.
    """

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
        """Deep Agent 생성."""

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

        # 2. 핵심 도구 생성 (sub-agent 전용으로 격리될 5개)
        search_by_category = create_search_by_category_tool(influencer_repo)
        search_by_platform = create_search_by_platform_tool(influencer_repo)
        search_by_followers = create_search_by_followers_tool(influencer_repo)
        get_details = create_get_influencer_details_tool(influencer_repo)
        calc_score = create_calculate_match_score_tool(influencer_repo)

        # 3. 보조 도구 (메인 agent 직접 사용 가능)
        supplementary_tools = [
            *NEO4J_TOOLS,
            *LLAMAINDEX_TOOLS,
            *(create_ad_history_tools(ad_post_repo) if ad_post_repo else []),
            *REPUTATION_TOOLS,
        ]

        # 4. 전체 도구 풀 (메인 + sub-agent 합집합)
        # 참고: deepagents는 모든 도구를 전역 풀에 두고, sub-agent는 자신의 `tools`로
        # 부분집합을 받음. 메인이 핵심 5개를 직접 호출하지 않도록 프롬프트로 강제.
        all_tools = [
            search_by_category,
            search_by_platform,
            search_by_followers,
            get_details,
            calc_score,
            *supplementary_tools,
        ]

        # 5. Sub-agent 정의 (도구군 기준 3개)
        subagents: list[SubAgent] = [
            {
                "name": "search-agent",
                "description": (
                    "카테고리/플랫폼/팔로워 범위로 인플루언서 후보를 검색하여 "
                    "`/candidates.json`에 저장합니다. 광고 정보(컨셉, 아이템, 카테고리, "
                    "선호 플랫폼)를 전달하세요."
                ),
                "system_prompt": SEARCH_SUBAGENT_PROMPT,
                "tools": [search_by_category, search_by_platform, search_by_followers],
                "middleware": [ProgressEmitterMiddleware("search-agent")],
            },
            {
                "name": "detail-agent",
                "description": (
                    "후보 인플루언서들의 상세 프로필을 조회하여 `/profiles.json`에 "
                    "저장합니다. `/candidates.json`이 먼저 존재해야 합니다."
                ),
                "system_prompt": DETAIL_SUBAGENT_PROMPT,
                "tools": [get_details],
                "middleware": [ProgressEmitterMiddleware("detail-agent")],
            },
            {
                "name": "scoring-agent",
                "description": (
                    "후보 인플루언서들의 매칭 점수를 계산하고 순위화하여 "
                    "`/scores.json`에 저장합니다. 광고 정보(ad_concept, ad_item, "
                    "target_categories, preferred_platforms)를 전달하세요."
                ),
                "system_prompt": SCORING_SUBAGENT_PROMPT,
                "tools": [calc_score],
                "middleware": [ProgressEmitterMiddleware("scoring-agent")],
            },
        ]

        # 6. Deep Agent 생성
        agent = create_deep_agent(
            model=llm,
            tools=all_tools,
            system_prompt=AGENT_SYSTEM_PROMPT,
            subagents=subagents,
            middleware=[ProgressEmitterMiddleware("main")],
        )

        return agent
