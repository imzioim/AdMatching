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
- full_state: 리포트 Agent 패스스루용 상세 데이터
"""

import json
from langchain_core.tools import tool


@tool
def call_recommendation_agent(
    target_categories: list[str],
    preferred_platforms: list[str],
    budget_max: int = None,
    priority_factors: list[str] = None,
    ad_concept: str = "",
    ad_item: str = "",
    advertiser: str = "",
    ad_goal: str = "",
    target_audience: str = "",
    ad_themes: list[str] = None,
    content_tone: str = "",
    content_format: list[str] = None,
    post_duration: str = "1개월",
    exclude_types: list[str] = None,
    budget: str = None,
    competitor_brands: list[str] = None,
) -> str:
    """추천 Agent를 호출하여 인플루언서 추천 결과를 반환합니다. (현재 Mock)

    Args:
        target_categories: 타겟 카테고리 목록
        preferred_platforms: 선호 플랫폼 목록
        budget_max: 최대 예산 (원). 예산이 팔로워 범위도 결정하므로 팔로워 조건 별도 불필요.
        budget: 예산 구간 라벨(예: "10만~50만원"). 실제 추천은 이 라벨을 우선 사용한다.
        priority_factors: 우선 고려 요소 목록
        ad_concept: 광고 컨셉
        ad_item: 광고 제품/서비스명
        advertiser: 광고주명
        ad_goal: 광고 목표
        target_audience: 타겟 오디언스 설명 (자유 텍스트)
        ad_themes: 광고 테마 키워드 목록
        content_tone: 콘텐츠 톤 설명 (자유 텍스트)
        content_format: 콘텐츠 형식 (피드/릴스/스토리)
        post_duration: 계약 기간 (1개월/3개월/6개월/1년)
        exclude_types: 제외할 인플루언서 유형 목록 (하드 필터)
        competitor_brands: 광고주가 지정한 경쟁사 브랜드명 목록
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
        "full_state": {
            "ad_item": ad_item,
            "advertiser": advertiser,
            "ad_concept": ad_concept,
            "target_categories": target_categories,
            "preferred_platforms": preferred_platforms,
            "budget": budget,
            "budget_max": budget_max,
        },
    }

    return json.dumps(mock_result, ensure_ascii=False, indent=2)
