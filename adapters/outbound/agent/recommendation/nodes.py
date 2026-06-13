"""Step 2~7 노드 (룰 기반 + 정량 + LLM 평가).

각 노드는 LangGraph 규약대로 (state, ...) -> 부분 state(dict) 를 반환한다.
repo/llm/search 의존성은 graph.py에서 closure로 주입한다.
"""

from datetime import date

from adapters.outbound.agent.recommendation.llm import LLMAnalysisClient, WebSearchClient
from adapters.outbound.agent.recommendation.read_model import InfluencerProfile
from adapters.outbound.agent.recommendation.repository import RecommendationRepositoryPort
from adapters.outbound.agent.recommendation.scoring import (
    NEGOTIABLE_RATIO,
    aggregate_brand_fit,
    aggregate_brand_safety,
    budget_max_won,
    build_collaboration_history,
    build_estimated_cost,
    classify_budget_status,
    compute_quantitative_metrics,
    compute_step2_scores,
    detect_competitor,
    detect_warnings,
    estimate_cost,
    infer_target_category,
    neutral_creative_analysis,
    neutral_legal_risk,
    neutral_reputation_raw,
    neutral_tone_analysis,
)
from adapters.outbound.agent.recommendation.state import (
    AgentState,
    BudgetGroup,
    Step3Candidate,
    Step3RemovedCandidate,
)

REFERENCE_TODAY = date(2026, 6, 13)  # 실제 운영: date.today(). mock 기준일에 맞춰 고정.
ACTIVITY_WINDOW_DAYS = 90
WARNING_UNIT = 0.05  # Warning 1개당 감점
WARNING_MAX_DEDUCTION = 0.30  # Warning 감점 상한
# 300만원 미만 = 단일 추천(top 3), 그 외 = 예산 그룹별 추천(9명)
_SMALL_BUDGETS = {"10만원 미만", "10만~50만원", "50만~100만원", "100만~300만원"}


def target_recommendation_count(budget: str) -> int:
    """최종 추천 목표 인원: 300만원 미만=3, 그 외=9."""
    return 3 if budget in _SMALL_BUDGETS else 9


def _safe(fn, fallback):
    """LLM/검색 호출 실패 시 fallback 반환 (Phase 5: 일시적 실패에 후보 유지)."""
    try:
        return fn()
    except Exception:
        return fallback


# ============================================================
# Step 2: 후보 풀 생성
# ============================================================
def _passes_activity(p: InfluencerProfile, today: date) -> bool:
    if p.is_private or not p.is_active:
        return False
    if p.last_post_date is None:
        return False
    return (today - p.last_post_date).days <= ACTIVITY_WINDOW_DAYS


def _target_n(budget: str) -> int:
    return 30 if budget in _SMALL_BUDGETS else 100


def step2_node(state: AgentState, repo: RecommendationRepositoryPort) -> dict:
    campaign = state["session"]["input"]
    all_profiles = repo.get_all_influencers()
    total = repo.count_all()

    # 1) 계정 활동 상태 점검
    active = [p for p in all_profiles if _passes_activity(p, REFERENCE_TODAY)]

    # 2) 예산 1차 컷 (budget_outlier 제거)
    pool: list[tuple[InfluencerProfile, str]] = []
    for p in active:
        bs = classify_budget_status(
            p.follower_count, campaign["budget"],
            campaign.get("content_format"), campaign.get("post_duration"),
        )
        if bs != "budget_outlier":
            pool.append((p, bs))

    # 3) 후보 선발 점수 산출 + 내림차순 정렬
    candidates = compute_step2_scores(pool, campaign)
    candidates.sort(key=lambda c: c["step2_score"], reverse=True)

    # 4) 상위 n명 추출
    top = candidates[: _target_n(campaign["budget"])]
    return {
        "step2": {
            "candidates": top,
            "meta": {
                "total_db_candidates": total,
                "passed_activity_check": len(active),
                "passed_budget_cut": len(pool),
                "extracted_top_n": len(top),
            },
        }
    }


# ============================================================
# Step 3: Hard Filter + 예산 정밀 컷
# ============================================================
def _removed(c: dict, reason: str, detail: str) -> Step3RemovedCandidate:
    return {
        "influencer_id": c["influencer_id"],
        "screen_name": c["screen_name"],
        "step2_score": c["step2_score"],
        "removed_at_step": 3,
        "removal_reason": reason,
        "removal_detail": detail,
        "is_operator_reviewed": False,
        "restored": False,
    }


def step3_node(state: AgentState, repo: RecommendationRepositoryPort) -> dict:
    campaign = state["session"]["input"]
    cands = state["step2"]["candidates"]
    profiles = {p.influencer_id: p for p in repo.get_by_ids([c["influencer_id"] for c in cands])}
    exclude = set(campaign.get("exclude_types") or [])
    max_won = budget_max_won(campaign["budget"])
    content_format = campaign.get("content_format")
    post_duration = campaign.get("post_duration")

    kept: list[Step3Candidate] = []
    removed: list[Step3RemovedCandidate] = []
    for c in cands:
        p = profiles[c["influencer_id"]]

        # --- 기본 하드필터 (사용자 선택 무관, 항상 적용) ---
        if p.content_flag:
            removed.append(_removed(c, "content_flag", "선정적/자극적 콘텐츠 비중이 높은 계정"))
            continue
        if p.reputation_flag == "danger":
            removed.append(_removed(c, "reputation_flag = danger", "심각한 논란 이력 확인"))
            continue

        # --- 선택적 하드필터: 경쟁사 (Phase 4에서 LLM 구현, 현재 stub=False) ---
        if "최근 경쟁사 광고 이력이 있는 계정" in exclude and detect_competitor(p, campaign["brand"]):
            removed.append(_removed(c, "competitor_detected", "경쟁사 협업 이력"))
            continue

        # --- 예산 정밀 컷 (budget_near_boundary 후보만) ---
        c3: Step3Candidate = {**c, "negotiation_flag": False, "estimated_cost": None}
        if c["budget_status"] == "budget_near_boundary" and max_won is not None:
            est = estimate_cost(p, content_format, post_duration)
            c3["estimated_cost"] = {
                "selected_format": est.selected_format,
                "is_default": est.is_default,
                "base_cost": est.base_cost,
                "reels_fallback": est.reels_fallback,
            }
            if est.final_cost <= max_won:
                c3["budget_status"] = "budget_fit"
            elif est.final_cost <= max_won * NEGOTIABLE_RATIO:
                c3["negotiation_flag"] = True
            else:
                removed.append(
                    _removed(c, "budget_outlier", f"추정 단가 {est.final_cost:,}원이 최대 예산의 120% 초과")
                )
                continue
        kept.append(c3)

    return {"step3": {"candidates": kept, "removed": removed}}


# ============================================================
# Step 4: 정량 평가 (지표·Warning·협업 이력·추정 단가)
# ============================================================
def step4_node(state: AgentState, repo: RecommendationRepositoryPort) -> dict:
    campaign = state["session"]["input"]
    cands = state["step3"]["candidates"]
    profiles = {p.influencer_id: p for p in repo.get_by_ids([c["influencer_id"] for c in cands])}
    target_cat = infer_target_category(campaign["product"], campaign["brand"])
    content_format = campaign.get("content_format")
    post_duration = campaign.get("post_duration")
    max_won = budget_max_won(campaign["budget"])

    out: list[dict] = []
    for c in cands:
        p = profiles[c["influencer_id"]]
        metrics = compute_quantitative_metrics(p)
        out.append({
            **c,
            "quantitative": metrics,
            "warnings": detect_warnings(p, metrics, content_format),
            "collaboration_history": build_collaboration_history(p, target_cat),
            "estimated_cost": build_estimated_cost(
                p, content_format, post_duration, c["budget_status"], c["negotiation_flag"], max_won
            ),
        })
    return {"step4": {"candidates": out}}


# ============================================================
# Step 5: 브랜드 핏 평가 (LLM)
# ============================================================
def step5_node(state: AgentState, repo: RecommendationRepositoryPort, llm: LLMAnalysisClient) -> dict:
    campaign = state["session"]["input"]
    cands = state["step4"]["candidates"]
    profiles = {p.influencer_id: p for p in repo.get_by_ids([c["influencer_id"] for c in cands])}

    kept: list[dict] = []
    removed: list[dict] = []
    for c in cands:
        p = profiles[c["influencer_id"]]
        tone = _safe(lambda: llm.analyze_tone(p, campaign), neutral_tone_analysis())
        creative = _safe(lambda: llm.analyze_creative(p, campaign), neutral_creative_analysis())
        brand_fit = aggregate_brand_fit(tone, creative)
        c5 = {**c, "tone_analysis": tone, "creative_analysis": creative, "brand_fit": brand_fit}
        if brand_fit["passed"]:
            kept.append(c5)
        else:
            removed.append({
                "influencer_id": c["influencer_id"],
                "screen_name": c["screen_name"],
                "removal_reason": f"brand_fit_score = {brand_fit['score']} (부적합)",
                "brand_fit_score": brand_fit["score"],
            })
    return {"step5": {"candidates": kept, "removed": removed}}


# ============================================================
# Step 6: 브랜드 세이프티 점검 (웹검색 + LLM)
# ============================================================
def step6_node(
    state: AgentState, repo: RecommendationRepositoryPort,
    llm: LLMAnalysisClient, search: WebSearchClient,
) -> dict:
    campaign = state["session"]["input"]
    cands = state["step5"]["candidates"]
    profiles = {p.influencer_id: p for p in repo.get_by_ids([c["influencer_id"] for c in cands])}
    today = REFERENCE_TODAY.isoformat()

    kept: list[dict] = []
    removed: list[dict] = []
    for c in cands:
        p = profiles[c["influencer_id"]]

        rep_results = _safe(lambda: search.reputation_search(p.screen_name), [])
        rep = _safe(lambda: llm.analyze_reputation(p.screen_name, rep_results), None)
        rep_failed = rep is None
        if rep_failed:
            rep = neutral_reputation_raw()
        reputation_risk = {
            "search_conducted_at": today,
            "new_issue_found": rep["new_issue_found"],
            "issue_severity": rep["issue_severity"],
            "issue_summary": rep["issue_summary"],
            "reputation_risk_score": rep["reputation_risk_score"],
            "reasoning": rep["reasoning"],
            "db_flag_updated": False,
            "operator_review_required": rep["issue_severity"] == "critical" or rep_failed,
        }
        legal_results = _safe(lambda: search.legal_search(p.screen_name, campaign["product"]), [])
        legal_risk = _safe(lambda: llm.analyze_legal(p, campaign, legal_results), neutral_legal_risk())
        brand_safety = aggregate_brand_safety(reputation_risk, legal_risk)

        c6 = {**c, "reputation_risk": reputation_risk, "legal_risk": legal_risk, "brand_safety": brand_safety}
        if brand_safety["passed"]:
            kept.append(c6)
        else:
            removed.append({
                "influencer_id": c["influencer_id"],
                "screen_name": c["screen_name"],
                "removal_reason": brand_safety["immediate_removal_reason"]
                or f"brand_safety_score = {brand_safety['score']} (위험)",
                "brand_safety_score": brand_safety["score"],
            })
    return {"step6": {"candidates": kept, "removed": removed}}


# ============================================================
# Step 7: 쇼트리스트 확정
# ============================================================
def _final_score(
    step2_score: float, brand_fit_score: float, brand_safety_score: float, warning_count: int
) -> tuple[float, float]:
    deduction = min(WARNING_MAX_DEDUCTION, warning_count * WARNING_UNIT)
    final = max(
        0.0,
        step2_score * 0.5
        + brand_fit_score * 0.3
        + (1 - brand_safety_score) * 0.2
        - deduction,
    )
    return round(final, 4), round(deduction, 4)


def _to_recommendation(c: dict, final: float, wc: int, wd: float, rank: int, group) -> dict:
    return {
        "rank": rank,
        "budget_group": group,
        "influencer_id": c["influencer_id"],
        "screen_name": c["screen_name"],
        "final_score": final,
        "step2_score": c["step2_score"],
        "brand_fit_score": c["brand_fit"]["score"],
        "brand_safety_score": c["brand_safety"]["score"],
        "warning_count": wc,
        "warning_deduction": wd,
        "budget_status": c["budget_status"],
        "negotiation_flag": c["negotiation_flag"],
    }


def _assign_budget_groups(
    enriched: list[tuple], profiles: dict[str, InfluencerProfile]
) -> tuple[dict[str, list[tuple]], dict[str, BudgetGroup]]:
    """팔로워 수 3분위로 low/medium/high 그룹 배정."""
    by_follower = sorted(enriched, key=lambda x: profiles[x[0]["influencer_id"]].follower_count)
    n = len(by_follower)
    id_to_group: dict[str, BudgetGroup] = {}
    for idx, item in enumerate(by_follower):
        if n >= 3:
            g: BudgetGroup = "low" if idx < n / 3 else ("medium" if idx < 2 * n / 3 else "high")
        else:
            g = "low"
        id_to_group[item[0]["influencer_id"]] = g
    groups: dict[str, list[tuple]] = {"low": [], "medium": [], "high": []}
    for item in enriched:
        groups[id_to_group[item[0]["influencer_id"]]].append(item)
    for g in groups:
        groups[g].sort(key=lambda x: (x[1], x[0]["step2_score"]), reverse=True)
    return groups, id_to_group


def step7_node(state: AgentState, repo: RecommendationRepositoryPort) -> dict:
    campaign = state["session"]["input"]
    cands = state["step6"]["candidates"]
    profiles = {p.influencer_id: p for p in repo.get_by_ids([c["influencer_id"] for c in cands])}
    grouped = campaign["budget"] not in _SMALL_BUDGETS

    # 후보별 최종 종합 점수 (브랜드 핏·세이프티 + Warning 감점)
    enriched = []
    for c in cands:
        wc = len(c["warnings"])
        final, wd = _final_score(c["step2_score"], c["brand_fit"]["score"], c["brand_safety"]["score"], wc)
        enriched.append((c, final, wc, wd))
    enriched.sort(key=lambda x: (x[1], x[0]["step2_score"]), reverse=True)

    recs: list[dict] = []
    selected: set[str] = set()
    id_to_group: dict[str, BudgetGroup] = {}

    if not grouped:
        for rank, (c, final, wc, wd) in enumerate(enriched[:3], 1):
            recs.append(_to_recommendation(c, final, wc, wd, rank, None))
            selected.add(c["influencer_id"])
    else:
        groups, id_to_group = _assign_budget_groups(enriched, profiles)
        chosen = {g: list(groups[g][:3]) for g in ("low", "medium", "high")}
        picked = {item[0]["influencer_id"] for g in chosen for item in chosen[g]}
        # 그룹이 3명 미만이면 남은 통과 후보(다음 순위)로 순서대로 보충
        leftover = sorted(
            (it for it in enriched if it[0]["influencer_id"] not in picked),
            key=lambda x: (x[1], x[0]["step2_score"]), reverse=True,
        )
        for g in ("low", "medium", "high"):
            while len(chosen[g]) < 3 and leftover:
                chosen[g].append(leftover.pop(0))
        for g in ("low", "medium", "high"):
            for rank, (c, final, wc, wd) in enumerate(chosen[g], 1):
                recs.append(_to_recommendation(c, final, wc, wd, rank, g))
                selected.add(c["influencer_id"])

    # 대기 목록 tier1: Step 6까지 통과했으나 순위에서 밀린 후보
    tier1 = [
        {
            "influencer_id": c["influencer_id"],
            "screen_name": c["screen_name"],
            "final_score": final,
            "budget_group": id_to_group.get(c["influencer_id"]) if grouped else None,
            "budget_status": c["budget_status"],
            "negotiation_flag": c["negotiation_flag"],
            "reason_not_selected": "그룹 내 순위 초과" if grouped else "최종 순위 초과",
            "warnings": [w["flag"] for w in c["warnings"]],
        }
        for (c, final, wc, wd) in enriched
        if c["influencer_id"] not in selected
    ]

    # 대기 목록 tier2: Step 3 제거 후보 중 경미 사유 (budget_outlier / caution)
    tier2 = [
        {
            "influencer_id": r["influencer_id"],
            "screen_name": r["screen_name"],
            "step2_score": r["step2_score"],
            "budget_status": "budget_outlier"
            if r["removal_reason"] == "budget_outlier"
            else "budget_near_boundary",
            "removal_reason": r["removal_reason"],
            "removal_detail": r["removal_detail"],
            "operator_review_required": True,
            "restored": False,
        }
        for r in state["step3"]["removed"]
        if r["removal_reason"] == "budget_outlier" or "caution" in r["removal_reason"]
    ]

    return {"step7": {"final_recommendations": recs, "waitlist": {"tier1": tier1, "tier2": tier2}}}
