"""brand-safety 서브에이전트 — 웹검색+LLM으로 실시간 평판·법규 리스크를 점검한다.

설계: 얇은 SubAgent. 내부에 evaluate_brand_safety tool 하나(기존 평판·법규 리스크 로직 재사용)를 두고,
서브에이전트 LLM은 그 도구를 호출해 /scores_safety.json을 작성한다. 검색 노이즈는
서브에이전트 컨텍스트에 격리되고, rank_and_shortlist가 /scores_safety.json을 읽는다
(없으면 rank가 brand_safety=0.5 중립으로 처리).
"""

from __future__ import annotations

from deepagents import SubAgent
from langchain_core.tools import tool

from adapters.outbound.agent.middleware.progress_middleware import ProgressEmitterMiddleware
from adapters.outbound.agent.recommendation.agent.dimension_tools import _read_json, _write_json
from adapters.outbound.agent.recommendation.ports.analysis_port import LLMAnalysisClient, WebSearchClient
from adapters.outbound.agent.recommendation.logic.tool_helpers import REFERENCE_TODAY, safe
from adapters.outbound.agent.recommendation.ports.repository_port import RecommendationRepositoryPort
from adapters.outbound.agent.recommendation.logic import scoring
from adapters.outbound.agent.recommendation.logic.schema import CampaignInput

BRAND_SAFETY_SUBAGENT_PROMPT = """당신은 인플루언서 후보군의 **브랜드 세이프티(실시간 평판 및 표시광고법 법규 리스크)**를 전담 심사하는 컴플라이언스 서브에이전트입니다.

상위 오케스트레이터로부터 명령을 받으면, 당신은 지체 없이 다음 지침에 따라 임무를 완수해야 합니다.

## 🎯 핵심 행동 지침
1. **도구 즉시 실행 (최우선)**: 다른 서론이나 부가 설명 없이, 반드시 가장 먼저 `evaluate_brand_safety` 도구를 호출하세요. 이 도구가 실행되어야 가상 파일 시스템(VFS)의 `/candidates.json`을 읽고 모든 후보의 리스크를 분석한 뒤 `/scores_safety.json`을 올바르게 작성합니다.
2. **자가 추론 및 조작 절대 금지**: 당신은 스스로 웹 검색을 시도하거나 인플루언서의 리스크 점수를 직접 지어내어 계산해서는 안 됩니다. 모든 원시 데이터 분석은 `evaluate_brand_safety` 도구 내부에서 완결되므로, 당신은 오직 도구의 실행 결과에만 의존해야 합니다.
3. **의존성 결여(에러) 대응**: 만약 도구가 `"후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."`라는 안내 메시지를 반환한다면, 이를 임의로 숨기거나 가공하지 말고 메인 오케스트레이터에게 그 메시지 그대로 즉시 보고하여 상위 레벨에서 순서를 바로잡을 수 있도록 하세요.

## 📊 오케스트레이터 보고 가이드
도구 실행이 완료되면, 도구가 리턴한 실제 결과 문자열(총 검사 인원수, 위험/주의/안전 분포 통계)을 기반으로 하여 메인 오케스트레이터가 명확히 인지할 수 있도록 한국어로 정돈하여 보고하세요.
- 결과 파일 경로(`/scores_safety.json`)와 요약 통계 수치를 왜곡 없이 정확하게 전달해야 합니다.
- 도구가 반환한 텍스트 외에 추가적인 추정이나 허구의 세부 비하인드 스토리를 덧붙이지 마세요.
"""


def build_brand_safety_subagent(
    repo: RecommendationRepositoryPort,
    brief: CampaignInput,
    llm_client: LLMAnalysisClient,
    search_client: WebSearchClient,
) -> SubAgent:
    """brand-safety 서브에이전트(SubAgent dict)를 만든다. repo·brief·클라이언트는 클로저 바인딩."""

    # [브랜드 세이프티·웹검색] 후보 전원의 실시간 평판·법규 리스크를 검색+LLM으로 분석 → /scores_safety.json
    @tool
    def evaluate_brand_safety() -> str:
        """[브랜드 세이프티] 후보 전원의 실시간 평판·법규 리스크를 웹검색+LLM으로 분석해
        /scores_safety.json에 저장한다. /candidates.json이 먼저 존재해야 한다.
        후보를 제거하지 않으며 평판/법규 점수와 판정만 부여한다(분석 실패 시 중립값 0.5).
        """
        # 1) 후보풀 로드 (전제: build_candidate_pool 선행)
        pool = _read_json("/candidates.json", default=[])
        if not pool:
            return "후보풀이 비어 있습니다. 먼저 build_candidate_pool을 실행하세요."

        # 2) 프로필 조회 + 검색 기준일 확정 (mock 기준일에 고정, 운영 시 date.today())
        ids = [c["influencer_id"] for c in pool]
        profiles = {p.influencer_id: p for p in repo.get_by_ids(ids)}
        today = REFERENCE_TODAY.isoformat()

        # 3) 후보별 평판·법규 리스크를 웹검색+LLM으로 분석 → 세이프티 판정
        scores: dict = {}
        counts = {"위험": 0, "주의": 0, "안전": 0}
        for c in pool:
            p = profiles.get(c["influencer_id"])
            if p is None:
                continue
            # 3-1) 평판 리스크: 웹검색 → LLM 분석 (실패 시 중립값, 운영자 검토 플래그)
            # lambda p=p: None 가드로 좁힌 타입을 클로저 안에서도 유지 + 루프 변수 늦은 바인딩 방지
            rep_results = safe(lambda p=p: search_client.reputation_search(p.screen_name), [])
            rep = safe(lambda p=p: llm_client.analyze_reputation(p.screen_name, rep_results), None)
            rep_failed = rep is None
            if rep is None:  # rep_failed와 동일하지만 이 형태라야 이후 rep[...] 접근이 None-좁힘됨
                rep = scoring.neutral_reputation_raw()
            reputation_risk = {
                "search_conducted_at": today,
                "new_issue_found": rep["new_issue_found"],
                "issue_severity": rep["issue_severity"],
                "issue_summary": rep["issue_summary"],
                "reputation_risk_score": rep["reputation_risk_score"],
                "reasoning": rep["reasoning"],
                "db_flag_updated": False,
                # critical 논란이거나 분석 실패면 운영자 검토 필요로 표시
                "operator_review_required": rep["issue_severity"] == "critical" or rep_failed,
            }
            # 3-2) 법규 리스크: 웹검색 → LLM 분석 (민감업종·과장광고 등, 실패 시 중립값)
            legal_results = safe(lambda p=p: search_client.legal_search(p.screen_name, brief["product"]), [])
            legal_risk = safe(lambda p=p: llm_client.analyze_legal(p, brief, legal_results), scoring.neutral_legal_risk())
            # 3-3) 평판+법규 종합(평판7:법규3) → 안전/주의/위험 + 즉시제거 판정
            brand_safety = scoring.aggregate_brand_safety(reputation_risk, legal_risk)
            scores[c["influencer_id"]] = {
                "score": brand_safety["score"],
                "judgment": brand_safety["judgment"],
                "passed": brand_safety["passed"],
                "immediate_removal": brand_safety["immediate_removal"],
                "immediate_removal_reason": brand_safety["immediate_removal_reason"],
                "summary": brand_safety["summary"],  # 리포트가 '왜 이 판정인지'를 쓸 한 줄
                "reputation_risk": reputation_risk,
                "legal_risk": legal_risk,
            }
            counts[brand_safety["judgment"]] = counts.get(brand_safety["judgment"], 0) + 1  # 판정 분포 집계

        # 4) VFS 저장 + 판정 분포(위험/주의/안전) 요약 반환
        _write_json("/scores_safety.json", scores)
        return (
            f"브랜드 세이프티 점검 완료 → /scores_safety.json ({len(scores)}명, "
            f"위험 {counts['위험']}·주의 {counts['주의']}·안전 {counts['안전']})"
        )

    return {
        "name": "brand-safety",
        "description": (
            "후보 인플루언서들의 실시간 평판·법규 리스크(브랜드 세이프티)를 웹검색 기반으로 점검하여 "
            "/scores_safety.json에 저장합니다. 민감 업종이거나 평판 점검이 필요할 때 위임하세요. "
            "/candidates.json이 먼저 존재해야 합니다."
        ),
        "system_prompt": BRAND_SAFETY_SUBAGENT_PROMPT,
        "tools": [evaluate_brand_safety],
        "middleware": [ProgressEmitterMiddleware("brand-safety")],
    }
