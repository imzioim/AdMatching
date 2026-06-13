"""추천 sub-agent 그래프 조립 + 진입점.

흐름: START → Step2 → Step3 → Step4 → Step5 → Step6 → Step7 → END.
- Step5·6은 LLM/웹검색 포트(llm, search)에 의존 — 기본값은 결정론적 Fake.
- `recommend(brief, repo, llm=..., search=...)`가 supervisor에게 노출되는 유일한 진입점.
  실제 LLM을 쓰려면 langchain_llm 의 어댑터를 llm/search 인자로 주입한다.
"""

from langgraph.graph import END, START, StateGraph

from adapters.outbound.agent.recommendation.llm import LLMAnalysisClient, WebSearchClient
from adapters.outbound.agent.recommendation.nodes import (
    step2_node,
    step3_node,
    step4_node,
    step5_node,
    step6_node,
    step7_node,
    target_recommendation_count,
)
from adapters.outbound.agent.recommendation.repository import RecommendationRepositoryPort
from adapters.outbound.agent.recommendation.state import (
    AgentState,
    CampaignInput,
    RecommendationResult,
)


def build_recommendation_graph(
    repo: RecommendationRepositoryPort, llm: LLMAnalysisClient, search: WebSearchClient
):
    """repo/llm/search를 closure로 주입해 컴파일된 LangGraph를 반환."""
    graph = StateGraph(AgentState)
    graph.add_node("step2", lambda s: step2_node(s, repo))
    graph.add_node("step3", lambda s: step3_node(s, repo))
    graph.add_node("step4", lambda s: step4_node(s, repo))
    graph.add_node("step5", lambda s: step5_node(s, repo, llm))
    graph.add_node("step6", lambda s: step6_node(s, repo, llm, search))
    graph.add_node("step7", lambda s: step7_node(s, repo))
    graph.add_edge(START, "step2")
    graph.add_edge("step2", "step3")
    graph.add_edge("step3", "step4")
    graph.add_edge("step4", "step5")
    graph.add_edge("step5", "step6")
    graph.add_edge("step6", "step7")
    graph.add_edge("step7", END)
    return graph.compile()


def _build_result(final_state: dict) -> RecommendationResult:
    step2 = final_state.get("step2") or {"candidates": []}
    step7 = final_state.get("step7") or {
        "final_recommendations": [], "waitlist": {"tier1": [], "tier2": []}
    }
    recs = step7["final_recommendations"]
    removed_total = sum(
        len((final_state.get(step) or {}).get("removed", []))
        for step in ("step3", "step5", "step6")
    )

    target = target_recommendation_count(final_state["session"]["input"]["budget"])
    if len(recs) >= target:
        status = "success"
    elif recs or step2["candidates"]:
        status = "insufficient_results"  # 후보는 있었으나 목표 인원 미달
    else:
        status = "no_candidates"

    return {
        "status": status,
        "recommendations": recs,
        "waitlist": step7["waitlist"],
        "meta": {
            "total_candidates_step2": len(step2["candidates"]),
            "total_passed_step7": len(recs),
            "total_removed": removed_total,
        },
        "full_state": final_state,  # 리포트 생성 agent용 누적 State
    }


def recommend(
    brief: CampaignInput,
    repo: RecommendationRepositoryPort,
    llm: LLMAnalysisClient | None = None,
    search: WebSearchClient | None = None,
) -> RecommendationResult:
    """확정된 캠페인 브리프 → 추천 결과. sub-agent의 유일한 외부 진입점.

    llm/search 미지정 시 결정론적 Fake로 동작한다(외부 런타임 불필요).
    """
    if llm is None or search is None:
        from adapters.outbound.agent.recommendation.mocks import (
            FakeLLMAnalysisClient,
            FakeWebSearchClient,
        )

        llm = llm or FakeLLMAnalysisClient()
        search = search or FakeWebSearchClient()

    graph = build_recommendation_graph(repo, llm, search)
    initial: dict = {
        "session": {"input": brief},
        "step2": None, "step3": None, "step4": None,
        "step5": None, "step6": None, "step7": None,
    }
    final_state = graph.invoke(initial)
    return _build_result(final_state)
