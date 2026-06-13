"""추천 Agent Mock 툴.

현진님 Recommendation Agent + RAG가 구현되기 전까지 사용하는 Mock입니다.
실제 연결 시 이 파일을 교체하면 됩니다.
"""

import json
from langchain_core.tools import tool


@tool
def call_recommendation_agent(
    ad_concept: str,
    ad_item: str,
    advertiser: str,
    ad_goal: str,
    priority_factors: str,
    target_categories: str,
    preferred_platforms: str,
    budget_max: int = None,
    min_followers: int = None,
    max_followers: int = None,
) -> str:
    """추천 Agent를 호출하여 인플루언서 추천 결과를 반환합니다. (현재 Mock)

    Args:
        ad_concept: 광고 컨셉
        ad_item: 광고 제품/서비스명
        advertiser: 광고주명
        ad_goal: 광고 목표
        priority_factors: 우선 고려 요소 (쉼표 구분 문자열)
        target_categories: 타겟 카테고리 (쉼표 구분 문자열)
        preferred_platforms: 선호 플랫폼 (쉼표 구분 문자열)
        budget_max: 최대 예산 (원)
        min_followers: 최소 팔로워 수
        max_followers: 최대 팔로워 수
    """
    mock_result = [
        {
            "id": "mock-001",
            "name": "김라이프 (@life_kim)",
            "categories": ["Lifestyle", "Beauty"],
            "platform": "instagram",
            "followers": 150000,
            "engagement_rate": 4.2,
            "reason": f"'{ad_item}' 광고와 높은 카테고리 적합도, {ad_goal} 목표에 최적화된 팔로워 구성",
        },
        {
            "id": "mock-002",
            "name": "박테크 (@tech_park)",
            "categories": ["Tech", "Lifestyle"],
            "platform": "youtube",
            "followers": 320000,
            "engagement_rate": 3.8,
            "reason": f"{advertiser} 브랜드 이미지와 일치하는 콘텐츠 스타일",
        },
        {
            "id": "mock-003",
            "name": "이푸드 (@food_lee)",
            "categories": ["Food", "Lifestyle"],
            "platform": "instagram",
            "followers": 89000,
            "engagement_rate": 5.1,
            "reason": "높은 참여율과 광고 이력 적음, 신뢰도 높음",
        },
    ]
    return json.dumps(mock_result, ensure_ascii=False, indent=2)
