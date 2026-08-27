"""추천 Agent Mock 툴.

현진님 Recommendation Agent + RAG가 구현되기 전까지 사용하는 Mock입니다.
실제 연결 시 이 파일을 교체하면 됩니다.

실제 출력 구조:
- recommendations: rank, budget_group, influencer_id, screen_name,
                   final_score, base_score, brand_fit_score, brand_safety_score,
                   warning_count, warning_deduction, budget_status, negotiation_flag
- waitlist:
    tier1: 평가 통과했으나 최종 순위 밖 (reason_not_selected, warnings)
    tier2: budget_outlier 등 운영자 검토 필요 (removal_reason, operator_review_required)
- meta: total_candidates, total_recommended, total_removed
    removed_breakdown:
      activity_filtered: 비공개·비활동·장기 미게시 탈락
      budget_cut:        예산 대비 팔로워 과다 탈락
      hard_excluded:     하드필터(콘텐츠/평판/경쟁사) 탈락
      safety_removed:    brand-safety 즉시제거(평판·법규 리스크) → waitlist.tier2, 복구 불가
      final_unselected:  평가 통과했으나 최종 순위 밖 → waitlist.tier1

실제 recommend() 출력과 **같은 키 3개**(recommendations / waitlist / meta)만 돌려준다.
예전에는 mock에만 full_state가 있어 supervisor 프롬프트가 실제로는 없는 필드를 가리켰다(이슈 #17).
리포트가 쓸 판단 근거는 이제 recommendations의 각 후보 안에 들어 있다.
"""

import json
from langchain_core.tools import tool


@tool
def call_recommendation_agent(
    target_categories: list[str],
    preferred_platforms: list[str],
    target_audience: str = "",
    ad_themes: list[str] = None,
    content_tone: str = "",
    budget: str = None,
    exclude_types: list[str] = None,
) -> str:
    """추천 Agent를 호출하여 인플루언서 추천 결과를 반환합니다. (현재 Mock)

    광고주가 입력한 값(예산·우선 고려 요소·제외 유형·게시 조건 등)은 이 도구가 직접
    읽으므로 **옮겨 적지 마세요.** 아래 인자만 넘기면 됩니다.

    `budget`·`exclude_types`만 예외입니다. 이 둘은 **복구 도구가 방금 만들어낸 값**이라
    도구가 알 수 없어, 완화했을 때만 인자로 알려줘야 합니다.
      - 넘기면 → 그 값이 광고주 선택을 대신합니다
      - 안 넘기면 → 광고주가 고른 값이 그대로 쓰입니다
    그래서 1차 호출에는 넘기지 않는 게 맞습니다. 넘기면 이미 도구가 가진 값을 굳이
    옮겨 적는 셈이고, 그 과정에서 글자가 바뀌면 그 조건이 조용히 사라집니다.

    Args:
        target_categories: `parse_ad_request`가 추출한 타겟 카테고리 목록
        preferred_platforms: `parse_ad_request`가 추출한 선호 플랫폼 목록
        target_audience: `parse_ad_request`가 추출한 타겟 오디언스
        ad_themes: `parse_ad_request`가 추출한 광고 테마
        content_tone: `parse_ad_request`가 추출한 콘텐츠 톤
        budget: **재시도할 때만** 넘기세요. `relax_budget`이 완화해 준 예산 구간 라벨.
        exclude_types: **재시도할 때만** 넘기세요. 항목을 덜어낸 제외 유형 목록.
    """
    mock_recommendations = [
        {
            "rank": 1,
            "budget_group": None,
            "influencer_id": "mock-001",
            "screen_name": "life_kim",
            "final_score": 0.82,
            "base_score": 0.78,
            "brand_fit_score": 0.85,
            "brand_safety_score": 0.12,
            "warning_count": 1,
            "warning_deduction": 0.05,
            "budget_status": "budget_fit",
            "negotiation_flag": False,
        },
        {
            "rank": 2,
            "budget_group": None,
            "influencer_id": "mock-002",
            "screen_name": "tech_park",
            "final_score": 0.74,
            "base_score": 0.71,
            "brand_fit_score": 0.69,
            "brand_safety_score": 0.20,
            "warning_count": 0,
            "warning_deduction": 0.0,
            "budget_status": "budget_near_boundary",
            "negotiation_flag": True,
        },
        {
            "rank": 3,
            "budget_group": None,
            "influencer_id": "mock-003",
            "screen_name": "food_lee",
            "final_score": 0.68,
            "base_score": 0.65,
            "brand_fit_score": 0.72,
            "brand_safety_score": 0.08,
            "warning_count": 0,
            "warning_deduction": 0.0,
            "budget_status": "budget_fit",
            "negotiation_flag": False,
        },
    ]

    mock_result = {
        "recommendations": mock_recommendations,
        "waitlist": {
            "tier1": [
                {
                    "influencer_id": "mock-004",
                    "screen_name": "beauty_choi",
                    "final_score": 0.63,
                    "budget_group": None,
                    "budget_status": "budget_fit",
                    "negotiation_flag": False,
                    "reason_not_selected": "최종 순위 초과",
                    "warnings": [],
                }
            ],
            "tier2": [
                {
                    "influencer_id": "mock-005",
                    "screen_name": "macro_jung",
                    "base_score": 0.61,
                    "budget_status": "budget_near_boundary",
                    "removal_reason": "budget_outlier",
                    "removal_detail": "예상 단가가 예산의 1.2배 초과",
                    "operator_review_required": True,
                    "restored": False,
                }
            ],
        },
        "meta": {
            "total_candidates": 13,
            "total_recommended": 3,
            "total_removed": 10,
            "removed_breakdown": {
                "activity_filtered": 2,
                "budget_cut": 1,
                "hard_excluded": 3,
                "safety_removed": 0,
                "final_unselected": 4,
            },
        },
    }

    return json.dumps(mock_result, ensure_ascii=False, indent=2)
