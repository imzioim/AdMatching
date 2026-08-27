"""Supervisor 입력 파싱 툴.

사용자 자유 텍스트(ad_concept, ad_item, advertiser)에서
target_categories, target_audience, content_tone을
LLM structured output으로 추출합니다.

광고주가 폼에서 고른 값(예산·우선 고려 요소·제외 유형 등)은 LLM을 거치지 않고
CampaignContext로 직접 받아, 추출 결과와 함께 돌려줍니다.
"""

import json
from typing import Any

from langchain.tools import ToolRuntime, tool

from adapters.outbound.agent.supervisor.campaign_context import CampaignContext, resolve
from pydantic import BaseModel


VALID_CATEGORIES = [
    "Beauty", "Fashion", "Tech", "Food",
    "Travel", "Fitness", "Gaming", "Music", "Education", "Lifestyle",
]

_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Beauty": ["뷰티", "화장품", "스킨케어", "메이크업", "립스틱", "파운데이션", "beauty", "cosmetic", "skincare"],
    "Fashion": ["패션", "의류", "옷", "가방", "신발", "액세서리", "fashion", "clothing", "apparel"],
    "Tech": ["테크", "기술", "전자", "IT", "앱", "소프트웨어", "가전", "tech", "gadget", "software"],
    "Food": ["식품", "음식", "음료", "먹거리", "요리", "베이커리", "food", "beverage", "snack"],
    "Travel": ["여행", "관광", "호텔", "항공", "숙박", "travel", "tourism", "hotel"],
    "Fitness": ["피트니스", "헬스", "운동", "다이어트", "요가", "fitness", "gym", "workout", "health"],
    "Gaming": ["게임", "gaming", "게이밍", "e스포츠", "콘솔", "game"],
    "Music": ["음악", "뮤직", "악기", "공연", "music", "concert", "audio"],
    "Education": ["교육", "학습", "강의", "공부", "튜터링", "education", "learning", "study"],
    "Lifestyle": ["라이프스타일", "생활", "인테리어", "홈", "친환경", "lifestyle", "home", "eco"],
}


def _fallback_categories(
    ad_item: str, advertiser: str, target_audience: str, content_tone: str,
) -> list[str]:
    """LLM이 카테고리를 하나도 못 뽑았을 때 광고 정보 키워드로 대신 추론한다."""
    text = f"{ad_item} {advertiser} {target_audience} {content_tone}".lower()
    matched = [c for c, keywords in _CATEGORY_KEYWORDS.items() if any(kw in text for kw in keywords)]
    return matched or ["Lifestyle"]


class ParsedAdFields(BaseModel):
    target_categories: list[str]
    target_audience: str
    content_tone: str


_PARSE_PROMPT = """다음 광고 정보를 분석하여 아래 항목을 추출하세요.

광고 컨셉: {ad_concept}
광고 아이템: {ad_item}
광고주: {advertiser}

## 추출 항목

### target_categories (카테고리)
선택 가능한 목록에서 관련성 높은 것만 고르세요: {categories}
억지로 많이 넣지 마세요.

### target_audience (타겟 오디언스)
이 광고가 도달하고자 하는 타겟의 **연령대와 성별**만 작성하세요.

입력에 연령대·성별이 명시되어 있으면 그대로 반영하세요.
명시되어 있지 않다면 광고 컨셉·아이템·광고주 정보를 바탕으로 가장 가능성 높은 연령대와
성별을 추론해서 작성하세요. 추론한 경우에도 반드시 값을 채우세요 — 빈 값이나
"정보 없음"으로 남기지 마세요.
특정 연령·성별에 국한되지 않는 광고라면 "전 연령", "남녀 무관"처럼 작성하세요.

예:
"20~30대 여성"
"10~20대 남성"
"전 연령 남녀"
"30~40대 여성 중심"

### content_tone (콘텐츠 톤)
이 광고에 어울리는 콘텐츠 분위기를 한 문장으로 작성하세요.

아래 두 가지 관점을 조합하여 작성하세요:
- 분위기/감성: 진솔한, 따뜻한, 감성적인, 유머러스한, 세련된, 활기찬, 차분한, 고급스러운
- 전달 방식: 일상에 자연스럽게 녹이는, 정보 전달 중심의, 스토리텔링 방식의, 체험/리뷰 중심의

입력에 톤에 대한 힌트가 없으면 타겟 오디언스와 제품 특성을 바탕으로 자연스럽게 판단하세요.
억지로 여러 형용사를 나열하지 말고 핵심 분위기 2~3가지만 담아주세요.

예:
"진솔하고 따뜻한 감성으로 일상에 자연스럽게 녹이는"
"트렌디하고 유머러스한 숏폼 스타일"
"전문성과 신뢰감을 앞세운 정보 전달 중심"
"고급스럽고 세련된 라이프스타일 스토리텔링"
"""


def create_parse_ad_request_tool(llm: Any):
    structured_llm = llm.with_structured_output(ParsedAdFields)

    @tool
    def parse_ad_request(runtime: ToolRuntime[CampaignContext]) -> str:
        """광고 정보에서 카테고리, 타겟 오디언스, 콘텐츠 톤을 추출합니다.

        **인자가 없습니다.** 광고주가 입력한 값은 이 도구가 직접 읽으므로 옮겨 적을 필요가
        없습니다. 호출만 하면 됩니다.

        Returns:
            추출 결과 + 광고주 입력값이 함께 담긴 JSON 문자열
        """
        campaign = resolve(runtime)
        prompt = _PARSE_PROMPT.format(
            ad_concept=campaign.ad_concept,
            ad_item=campaign.ad_item,
            advertiser=campaign.advertiser,
            categories=", ".join(VALID_CATEGORIES),
        )
        result: ParsedAdFields = structured_llm.invoke(prompt)

        categories = [c for c in result.target_categories if c in VALID_CATEGORIES]
        if not categories:
            categories = _fallback_categories(
                ad_item=campaign.ad_item,
                advertiser=campaign.advertiser,
                target_audience=result.target_audience,
                content_tone=result.content_tone,
            )

        # 반환에는 성격이 다른 두 종류가 섞인다(아래 ①②). 섞어 두는 이유는 ②가 LLM의
        # **판단 재료**라서다 — 예를 들어 hard_excluded가 많을 때 exclude_types에서 뭘 뺄지
        # 고르려면 목록을 눈으로 봐야 한다. 보여주되 나르게 하지는 않는다.
        return json.dumps(
            {
                # ① LLM이 방금 만들어낸 값 — 여기 말고는 없으므로 다음 도구에 **넘겨야** 한다
                "target_categories": categories,
                "target_audience": result.target_audience,
                "content_tone": result.content_tone,
                # ② 광고주가 폼에 넣은 값 — **보라고 주는 것이지 옮겨 적으라고 주는 게 아니다.**
                # call_recommendation_agent가 같은 context를 직접 읽으므로 인자로 넘길 이유가
                # 없고, 넘기면 값이 LLM을 한 번 더 지나며 표기가 흔들린다(campaign_context 참고).
                "budget": campaign.budget,
                "priority_factors": list(campaign.priority_factors),
                "ad_goal": campaign.ad_goal,
                "content_format": list(campaign.content_format) or ["피드"],
                "post_duration": campaign.post_duration or "1개월",
                "exclude_types": list(campaign.exclude_types),
                "competitor_brands": list(campaign.competitor_brands),
            },
            ensure_ascii=False,
        )

    return parse_ad_request
