"""추천 Agent 실제 호출 툴 (supervisor ↔ 추천 통합 배선).

supervisor가 mock 대신 실제 추천 파이프라인(`run_recommendation`)을 호출하도록,
repo를 클로저로 바인딩한 `@tool`을 만든다. 시그니처/반환(JSON 문자열)은 mock
`call_recommendation_agent`과 동일한 drop-in이라 supervisor 프롬프트/LLM 동작은 그대로다.

seam: `run_recommendation(repo, **flat_kwargs)` — `map_input`이 평면 입력을
`CampaignInput`으로 정규화하고 `recommend()`가 실행한다. repo는 호출측(container)이 주입.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Optional

from langchain_core.tools import tool

from adapters.outbound.agent.recommendation.recommendation_agent_factory import (
    run_recommendation,
)

if TYPE_CHECKING:
    from adapters.outbound.agent.recommendation.ports.repository_port import (
        RecommendationRepositoryPort,
    )


def create_call_recommendation_tool(repo: "RecommendationRepositoryPort"):
    """repo를 바인딩한 실제 `call_recommendation_agent` 툴을 생성한다.

    `mock.recommendation_mock.call_recommendation_agent`과 시그니처가 동일하며
    (반환도 동일한 JSON 문자열), 하드코딩 mock 대신 `run_recommendation(repo, ...)`로
    실제 추천 결과를 만든다는 점만 다르다.
    """

    @tool
    def call_recommendation_agent(
        target_categories: list[str],
        preferred_platforms: list[str],
        budget_max: Optional[int] = None,
        priority_factors: Optional[list[str]] = None,
        ad_concept: str = "",
        ad_item: str = "",
        advertiser: str = "",
        ad_goal: str = "",
        target_audience: str = "",
        ad_themes: Optional[list[str]] = None,
        content_tone: str = "",
        content_format: Optional[list[str]] = None,
        post_duration: str = "1개월",
        exclude_types: Optional[list[str]] = None,
        budget: Optional[str] = None,
        competitor_brands: Optional[list[str]] = None,
    ) -> str:
        """추천 Agent를 호출하여 인플루언서 추천 결과를 반환합니다.

        Args:
            target_categories: 타겟 카테고리 목록
            preferred_platforms: 선호 플랫폼 목록
            budget_max: 최대 예산 (원). 예산이 팔로워 범위도 결정하므로 팔로워 조건 별도 불필요.
            priority_factors: 우선 고려 요소 목록
            ad_concept: 광고 컨셉
            ad_item: 광고 제품/서비스명
            advertiser: 광고주명
            ad_goal: 광고 목표
            target_audience: 타겟 오디언스 설명 (자유 텍스트, 추천은 현재 미사용)
            ad_themes: 광고 테마 키워드 목록 (추천은 현재 미사용)
            content_tone: 콘텐츠 톤 설명 (자유 텍스트) → 내부 brand_tone으로 매핑
            content_format: 콘텐츠 형식 (피드/릴스/스토리)
            post_duration: 계약 기간 (1개월/3개월/6개월/1년)
            exclude_types: 제외할 인플루언서 유형 목록 (하드 필터)
            competitor_brands: 광고주가 지정한 경쟁사 브랜드명 목록. '최근 경쟁사 광고 이력이 있는
                계정'을 제외 유형으로 고른 경우, 이 브랜드와 협업 이력이 있는 후보가 제외된다.
                목록이 비어 있으면 해당 필터는 적용되지 않는다.
            budget: 예산 구간 라벨(예: "10만~50만원"). 주어지면 budget_max보다 우선(무손실).
        """
        # map_input이 필요로 하는 평면 입력. 없는 리스트 인자는 []/None으로 정규화한다.
        # (RecommendationRequest에 없는 여분 키는 map_input이 무시한다.)
        request = {
            "ad_concept": ad_concept,
            "ad_item": ad_item,
            "advertiser": advertiser,
            "ad_goal": ad_goal,
            "priority_factors": priority_factors or [],
            "target_categories": target_categories or [],
            "preferred_platforms": preferred_platforms or [],
            "budget_max": budget_max,
            "budget": budget,
            "content_format": content_format,
            "post_duration": post_duration,
            "content_tone": content_tone,
            "exclude_types": exclude_types,
            "competitor_brands": competitor_brands,
            # 추천 미사용(map_input이 무시) — supervisor 계약 유지를 위해 전달
            "target_audience": target_audience,
            "ad_themes": ad_themes,
        }
        result = run_recommendation(repo, **request)
        return json.dumps(result, ensure_ascii=False, indent=2)

    return call_recommendation_agent
