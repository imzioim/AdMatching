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

from langchain.tools import ToolRuntime, tool

from adapters.outbound.agent.recommendation.adapters.input_adapter import _VALID_BUDGETS
from adapters.outbound.agent.recommendation.logic.scoring import normalize_budget_label
from adapters.outbound.agent.supervisor.campaign_context import CampaignContext, resolve

from adapters.outbound.agent.recommendation.recommendation_agent_factory import (
    run_recommendation,
)

if TYPE_CHECKING:
    from adapters.outbound.agent.recommendation.ports.repository_port import (
        RecommendationRepositoryPort,
    )


def create_call_recommendation_tool(repo: RecommendationRepositoryPort):
    """repo를 바인딩한 실제 `call_recommendation_agent` 툴을 생성한다.

    `mock.recommendation_mock.call_recommendation_agent`과 시그니처가 동일하며
    (반환도 동일한 JSON 문자열), 하드코딩 mock 대신 `run_recommendation(repo, ...)`로
    실제 추천 결과를 만든다는 점만 다르다.
    """

    @tool
    def call_recommendation_agent(
        # LLM이 채우는 인자가 아니다 — LangGraph가 실행 시 주입하고, LLM에게 노출되는
        # tool_call_schema에서는 빠진다(args_schema에는 남는다). 광고주가 폼에 넣은 값이
        # 이 통로로 LLM을 거치지 않고 들어온다(campaign_context 참고).
        # 아래 인자들과 성격이 달라 맨 앞에 둔다 — 위치는 동작에 영향이 없다.
        runtime: ToolRuntime[CampaignContext],
        target_categories: list[str],
        preferred_platforms: list[str],
        target_audience: str = "",
        ad_themes: Optional[list[str]] = None,
        content_tone: str = "",
        budget: Optional[str] = None,
        exclude_types: Optional[list[str]] = None,
    ) -> str:
        """추천 Agent를 호출하여 인플루언서 추천 결과를 반환합니다.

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
            target_audience: `parse_ad_request`가 추출한 타겟 오디언스 (추천은 현재 미사용)
            ad_themes: `parse_ad_request`가 추출한 광고 테마 (추천은 현재 미사용)
            content_tone: `parse_ad_request`가 추출한 콘텐츠 톤 → 내부 brand_tone으로 매핑
            budget: **재시도할 때만** 넘기세요. `relax_budget`이 완화해 준 예산 구간 라벨.
                생략하면 광고주가 고른 예산을 그대로 씁니다.
            exclude_types: **재시도할 때만** 넘기세요. 항목을 덜어낸 제외 유형 목록.
                생략하면 광고주가 고른 목록을 그대로 씁니다.
        """
        # 광고주 입력은 context에서 직접 읽는다 — LLM이 값을 재타이핑하면 표기가 흔들려
        # 조용히 뭉개질 수 있다(예산 라벨의 물결 한 글자로 예산 필터가 통째로 풀린다).
        campaign = resolve(runtime)

        # 복구 도구가 바꾼 값만 인자로 덮어쓴다. 예산은 **라벨 하나가 정본**이라 상한 금액을
        # 따로 넘기지 않는다 — 필요하면 추천 쪽이 라벨에서 구한다(둘을 따로 나르면 어긋난다).
        #
        # 알아볼 수 없는 라벨이 오면 **완화 요청을 통째로 무시하고 광고주 선택을 유지한다.**
        # 빈 값으로 흘려보내면 '아직 정해지지 않음'(상한 없음)이 되는데, 완화하려다 예산
        # 필터를 통째로 푸는 셈이다. 못 알아들었을 때 가장 관대한 쪽으로 떨어지면 안 된다.
        requested = normalize_budget_label(budget) if budget else ""
        effective_budget = requested if requested in _VALID_BUDGETS else campaign.budget
        effective_excludes = (
            list(exclude_types) if exclude_types is not None else list(campaign.exclude_types)
        )

        # map_input이 필요로 하는 평면 입력. (RecommendationRequest에 없는 여분 키는 무시된다.)
        request = {
            "ad_concept": campaign.ad_concept,
            "ad_item": campaign.ad_item,
            "advertiser": campaign.advertiser,
            "ad_goal": campaign.ad_goal,
            "priority_factors": list(campaign.priority_factors),
            "target_categories": target_categories or [],
            "preferred_platforms": preferred_platforms or [],
            "budget": effective_budget,
            "content_format": list(campaign.content_format) or None,
            "post_duration": campaign.post_duration or "1개월",
            "content_tone": content_tone,
            "exclude_types": effective_excludes,
            "competitor_brands": list(campaign.competitor_brands) or None,
            # 추천 미사용(map_input이 무시) — supervisor 계약 유지를 위해 전달
            "target_audience": target_audience,
            "ad_themes": ad_themes,
        }
        # 바깥(supervisor) 그래프의 config를 함께 내려보낸다 — 안 넘기면 추천이 config를
        # 새로 만들어 langfuse callbacks가 끊기고, **가장 오래 걸리는 구간이 trace에서
        # 통째로 사라진다.** 물려받는 건 callbacks뿐이다(_child_config 참고).
        result = run_recommendation(repo, parent_config=runtime.config, **request)
        return json.dumps(result, ensure_ascii=False, indent=2)

    return call_recommendation_agent
