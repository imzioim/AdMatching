"""추천 에이전트 팩토리.

결정론적 StateGraph(고정 순서) 대신 `deepagents.create_deep_agent`로
추천 에이전트를 조립한다(인자 내용은 dimension_tools / orchestrator_prompt / brand_safety_subagent로 분리).

설계
----
- 차원형: 각 평가 "차원"을 tool로 노출하고, 중간 가지치기 없이 점수만 누적한다.
  후보 정리는 하드 제외(check_hard_exclusions)와 최종 랭킹(rank_and_shortlist)에서만.
- 데이터 공유 = VFS 파일 (/candidates.json, /scores_*.json → 마지막에 결합).
- 대부분 tool + brand-safety subagent 1개 (웹검색 + 적응적 추론).
- 순서 강제 X — 메인 LLM이 캠페인 상황을 보고 어떤 차원을/어떤 순서·가중치로 쓸지 판단.
- 기존 로직(scoring.py / tool_helpers.py / analysis_port.py / analysis_prompts.py)은 각 tool/subagent 안에서 재사용.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

from deepagents import SubAgent, create_deep_agent
from pydantic import SecretStr

from config.settings import Settings

from adapters.outbound.agent.middleware.progress_middleware import ProgressEmitterMiddleware
from adapters.outbound.agent.recommendation.agent.orchestrator_prompt import RECOMMENDATION_SYSTEM_PROMPT
from adapters.outbound.agent.recommendation.agent.dimension_tools import build_recommendation_tools
from adapters.outbound.agent.recommendation.agent.brand_safety_subagent import build_brand_safety_subagent
from adapters.outbound.agent.recommendation.adapters.analysis_adapter import (
    DuckDuckGoSearchClient,
    LangChainLLMAnalysisClient,
)
from adapters.outbound.agent.recommendation.logic.schema import CampaignInput
from adapters.outbound.agent.recommendation.adapters.input_adapter import (
    RecommendationRequest,
    map_input,
)

if TYPE_CHECKING:
    # 포트 타입은 타입힌트 전용(런타임 미사용). 실제 구현은 analysis_adapter/mocks에서 주입된다.
    from adapters.outbound.agent.recommendation.ports.analysis_port import (
        LLMAnalysisClient,
        WebSearchClient,
    )


# [빌드 전용] deep agent를 조립해 "반환만" 한다(실행 X). recommend()가 내부에서 이걸 호출.
def create_recommendation_agent(
    *,
    repo,
    brief: CampaignInput,
    provider: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    temperature: float = 0.3,
    llm_client: LLMAnalysisClient | None = None,
    search_client: WebSearchClient | None = None,
):
    """추천 에이전트를 생성한다(요청별 brief를 클로저로 바인딩 → 요청마다 새로 빌드).

    Args:
        repo: 인플루언서 조회 포트(RecommendationRepositoryPort).
        brief: 이번 캠페인 입력(CampaignInput). tools/subagent에 클로저로 주입된다.
        provider: "ollama" | "openai" | "anthropic". 미지정 시 settings.llm_provider.
        model: 모델명. 미지정 시 settings.llm_model → provider별 기본값.
        api_key: openai/anthropic API 키. 미지정 시 settings에서.
        base_url: ollama 서버 URL. 미지정 시 settings.ollama_base_url.
        temperature: 추천 오케스트레이션 일관성을 위해 기본 0.3 (agent_factory의 0.7보다 낮춤).
        llm_client: LLM 분석 포트 구현. 미지정 시 LangChainLLMAnalysisClient(실제).
            테스트는 mocks.FakeLLMAnalysisClient를 주입해 LLM 없이 분석 로직을 검증할 수 있다.
        search_client: 웹검색 포트 구현. 미지정 시 DuckDuckGoSearchClient(실제).
            테스트는 mocks.FakeWebSearchClient를 주입해 네트워크 없이 돌릴 수 있다.

    Note:
        deep agent의 오케스트레이터 모델(create_deep_agent의 model)은 항상 provider 분기로
        실제 ChatModel을 만든다(구성만 하고 호출은 invoke 시점). 따라서 Fake 주입은 tool·
        subagent의 분석·검색 호출만 대체하며, 끝까지 invoke하려면 실제 LLM이 여전히 필요하다.
    """

    # ── ① model: deep agent 추론용 ChatModel (agent_factory 미러링 provider 분기) ──
    settings = Settings()
    provider = (provider or settings.llm_provider).lower()
    model = model or settings.llm_model

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        llm = ChatOllama(
            model=model or "qwen2.5:7b",
            base_url=base_url or settings.ollama_base_url,
            temperature=temperature,
            num_ctx=8192,
        )
    elif provider == "openai":
        from langchain_openai import ChatOpenAI

        openai_key = api_key or settings.openai_api_key
        # Pylance 오탐 회피: pydantic 필드 alias(api_key/model 등)를 생성자 파라미터로
        # 인식하지 못해 "No parameter named ..."를 띄움. 런타임은 정상이라 타입 검사만 무시.
        llm = ChatOpenAI(  # type: ignore[call-arg]
            api_key=SecretStr(openai_key) if openai_key else None,
            model=model or "gpt-4o",
            temperature=temperature,
        )
    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        anthropic_key = api_key or settings.anthropic_api_key
        # Pylance 오탐 회피: model의 alias(model_name) 및 phantom 필드(timeout/stop)를
        # 필수 인자로 잘못 합성해 "missing args"를 띄움. 런타임은 정상이라 타입 검사만 무시.
        llm = ChatAnthropic(  # type: ignore[call-arg]
            api_key=SecretStr(anthropic_key) if anthropic_key else None,
            model_name=model or "claude-sonnet-4-6",
            temperature=temperature,
        )
    else:
        raise ValueError(f"지원하지 않는 LLM 프로바이더: {provider}")

    # 분석/검색 포트 어댑터 구성 (tool·subagent 내부에서 LLM 분석·웹검색에 사용).
    # 주입이 없으면 실제 어댑터를 기본 사용 — 테스트는 Fake를 주입해 LLM·네트워크 없이 돌린다.
    llm_client = llm_client or LangChainLLMAnalysisClient(llm)
    search_client = search_client or DuckDuckGoSearchClient()

    # ── ② tools: 차원 평가 도구 6개 (repo·brief·llm_client 클로저 바인딩, VFS 읽기/쓰기) ──
    tools = build_recommendation_tools(repo, brief, llm_client)

    # ── ④ subagents: brand-safety (웹검색 평판/법규 + LLM → /scores_safety.json) ──
    subagents: list[SubAgent] = [
        build_brand_safety_subagent(repo, brief, llm_client, search_client),
    ]

    return create_deep_agent(
        model=llm,                    # ① 추론 모델 (위 provider 분기에서 생성)
        tools=tools,                  # ② 차원 평가 도구 6개
        system_prompt=RECOMMENDATION_SYSTEM_PROMPT,  # ③ 차원 자유 오케스트레이션
        subagents=subagents,          # ④ brand-safety
        middleware=[ProgressEmitterMiddleware("main")],  # ⑤ 진행상황 스트리밍
        response_format=None,         # ⑥ 미사용 — 출력은 VFS /recommendation.json (recommend가 추출)
        # brief는 context_schema 대신 클로저로 주입한다(요청별 brief를 tool·subagent에 박음):
        #   - deepagents가 context_schema를 서브에이전트에 전파하지 않아, context_schema로 가면
        #     brand-safety 서브에이전트가 brief를 받지 못한다(메인/서브 불일치).
        #   - recommend()가 요청마다 호출되므로 요청마다 새로 빌드하는 게 자연스럽다(재사용 이점 없음).
        # state_schema는 기본값(DeepAgentState) 사용 — 데이터는 VFS 파일로 공유.
        name="recommendation-agent",
    )


# ============================================================
# 진입점 — 기존 graph.py recommend()를 대체 (deep agent 기반)
# ============================================================
_KICKOFF = """다음 광고 캠페인에 맞는 인플루언서를 추천해주세요.

[캠페인 브리프]
{brief_text}

먼저 build_candidate_pool로 후보 풀을 만들고, 캠페인 상황에 맞춰 평가 도구를 선택·실행한 뒤
rank_and_shortlist로 최종 추천을 확정하세요."""


def _format_brief(brief: CampaignInput) -> str:
    """LLM 오케스트레이터가 상황 판단에 쓰도록 브리프를 텍스트로 정리."""
    lines = [
        f"- 광고 컨셉: {brief.get('ad_concept')}",
        f"- 제품: {brief.get('product')}",
        f"- 브랜드: {brief.get('brand')}",
        f"- 예산: {brief.get('budget')}",
        f"- 광고 목표: {brief.get('ad_goal')}",
        f"- 우선 고려 요소: {', '.join(brief.get('priority_factors') or [])}",
    ]
    cf = brief.get("content_format")
    if cf:
        lines.append(f"- 콘텐츠 형식: {', '.join(cf)}")
    pd = brief.get("post_duration")
    if pd:
        lines.append(f"- 계약 기간: {pd}")
    bt = brief.get("brand_tone")
    if bt:
        lines.append(f"- 브랜드 톤: {bt}")
    et = brief.get("exclude_types")
    if et:
        lines.append(f"- 제외 유형: {', '.join(et)}")
    return "\n".join(lines)


def _empty_result() -> dict:
    """에이전트가 /recommendation.json을 못 만든 경우의 빈 결과."""
    return {
        "recommendations": [],
        "waitlist": {"tier1": [], "tier2": []},
        "meta": {
            "total_candidates": 0,
            "total_recommended": 0,
            "total_removed": 0,
            "removed_breakdown": {
                "activity_filtered": 0,
                "budget_cut": 0,
                "hard_excluded": 0,
                "safety_removed": 0,
                "final_unselected": 0,
            },
        },
    }


def _extract_recommendation(state: dict) -> dict:
    """최종 state의 VFS에서 /recommendation.json을 꺼내 파싱한다(없으면 빈 결과)."""
    files = state.get("files") or {}
    data = files.get("/recommendation.json")
    content = data.get("content") if isinstance(data, dict) else data
    if not isinstance(content, str):
        return _empty_result()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return _empty_result()


def _child_config(recursion_limit: int, parent_config: dict | None) -> dict:
    """중첩 그래프에 넘길 RunnableConfig — 부모에서 **callbacks만** 물려받는다.

    통째로 물려받지 않는 이유: 부모 config에는 LangGraph 런타임이 넣은 `configurable`
    (thread_id·checkpoint_ns 등)·`run_id`가 들어 있어, 그대로 주면 중첩 그래프가 부모의
    체크포인트 자리를 덮어쓸 수 있다. 관측성(langfuse)에 필요한 건 callbacks뿐이다.
    recursion_limit은 추천 파이프라인이 자기 값을 쓴다(부모보다 스텝이 많다).
    """
    config: dict = {"recursion_limit": recursion_limit}
    callbacks = (parent_config or {}).get("callbacks")
    if callbacks:
        config["callbacks"] = callbacks
    return config


# [표준 진입점·실행] 정제된 CampaignInput을 받아 빌드→invoke(실행)→결과 dict 추출까지 한 번에.
def recommend(
    *,
    repo,
    brief: CampaignInput,
    provider: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    recursion_limit: int = 100,
    llm_client: LLMAnalysisClient | None = None,
    search_client: WebSearchClient | None = None,
    parent_config: dict | None = None,
) -> dict:
    """확정된 캠페인 브리프 → 추천 결과(RecommendationResult dict). 추천 sub-agent 진입점.

    deep agent를 빌드해 invoke하고, VFS의 /recommendation.json을 추출해 반환한다.
    (전체 LLM 오케스트레이션이 동작하려면 provider의 실제 LLM이 필요하다.
     llm_client/search_client는 분석·검색 포트의 Fake 주입용 — 테스트에서 활용.)

    `parent_config`는 이 함수를 부른 바깥 그래프의 RunnableConfig다. 여기서 config를
    새로 만들면 **바깥의 langfuse callbacks가 끊겨 추천 구간이 trace에서 통째로 누락된다**
    — 정작 가장 오래 걸리는 구간이다. supervisor 경로에서는 call_recommendation_agent가
    `runtime.config`를 넘겨준다.
    """
    agent = create_recommendation_agent(
        repo=repo, brief=brief, provider=provider, model=model, api_key=api_key, base_url=base_url,
        llm_client=llm_client, search_client=search_client,
    )
    kickoff = _KICKOFF.format(brief_text=_format_brief(brief))
    final_state = agent.invoke(
        # ("user", str) 튜플·평범한 dict는 런타임에 메시지로 변환됨(LangGraph). 정적 타입만 무시.
        {"messages": [("user", kickoff)]},  # type: ignore[arg-type]
        config=_child_config(recursion_limit, parent_config),
    )
    return _extract_recommendation(final_state)


# [통합 진입점] supervisor의 평면 입력을 정규화(map_input)해 recommend()에 넘기는 얇은 어댑터.
def run_recommendation(repo, *, parent_config: dict | None = None, **request) -> dict:
    """supervisor 평면 입력(RecommendationRequest 필드) → 추천 결과(RecommendationResult dict).

    supervisor 통합용 단일 진입점. call_recommendation_agent가 이 함수 하나만 호출하면 되도록
    map_input(입력 정규화)과 recommend(실행)를 묶는다. repo는 호출측(container)이 주입한다.
    RecommendationRequest에 없는 여분 키(target_audience 등)는 map_input이 무시한다.
    """
    return recommend(
        repo=repo,
        brief=map_input(cast(RecommendationRequest, request)),
        parent_config=parent_config,
    )
