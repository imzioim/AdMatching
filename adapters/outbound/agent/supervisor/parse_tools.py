"""Supervisor 입력 파싱 툴.

사용자 자유 텍스트(ad_concept, ad_item, advertiser)에서
target_categories, preferred_platforms, target_audience, ad_themes, content_tone을
LLM structured output으로 추출합니다.

구조화 입력(budget_max, priority_factors, ad_goal, content_format, post_duration, exclude_types)은
LLM 분석 없이 그대로 결과에 포함하여 반환합니다(패스스루).
"""

import json
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel


VALID_CATEGORIES = [
    "Beauty", "Fashion", "Tech", "Food",
    "Travel", "Fitness", "Gaming", "Music", "Education", "Lifestyle",
]

VALID_PLATFORMS = ["instagram", "youtube", "tiktok", "blog", "twitter"]


class ParsedAdFields(BaseModel):
    target_categories: list[str]
    preferred_platforms: list[str]
    target_audience: str
    ad_themes: list[str]
    content_tone: str


_PARSE_PROMPT = """다음 광고 정보를 분석하여 아래 항목을 추출하세요.

광고 컨셉: {ad_concept}
광고 아이템: {ad_item}
광고주: {advertiser}

## 추출 항목

### target_categories (카테고리)
선택 가능한 목록에서 관련성 높은 것만 고르세요: {categories}
억지로 많이 넣지 마세요.

### preferred_platforms (플랫폼)
선택 가능한 목록에서 광고에 적합한 것만 고르세요: {platforms}

### target_audience (타겟 오디언스)
이 광고가 도달하고자 하는 타겟을 한 문장으로 작성하세요.

연령, 성별, 관심사, 라이프스타일, 소비 성향이 드러나게 작성하세요.
입력에 명시되지 않은 정보는 과도하게 추정하지 마세요.
불명확하면 "타겟 정보가 구체적으로 주어지지 않음"이라고 작성하세요.

예:
"친환경에 관심 있는 20~30대 여성"
"게임을 즐기는 10~20대 남성"
"바쁜 일상 속에서 건강을 챙기고 싶은 직장인"
"감성적인 프리미엄 소비를 선호하는 20~30대"

### ad_themes (광고 테마)
광고 컨셉에서 핵심 키워드를 3~5개 추출하세요.

아래 유형 중 해당되는 것을 우선으로 추출하세요:
- 브랜드 가치/포지셔닝: 친환경, 프리미엄, 신뢰감, 자연주의
- 제품/서비스 특성: 가볍다, 오래가는, 간편한, 자연성분
- 캠페인 분위기/무드: 감성적, 트렌디, 유머러스, 도전적
- 타겟 라이프스타일: 미니멀, 홈카페, 홈트레이닝, 여행자

포함하지 말아야 할 것:
- "좋은", "최고", "저렴한" 같은 모호하고 범용적인 단어
- target_categories에 이미 포함된 카테고리명 중복 입력

예:
["친환경", "지속가능성", "제로웨이스트", "미니멀 라이프"]
["게이밍", "고성능", "e스포츠", "커뮤니티"]
["홈카페", "감성", "핸드드립", "일상 소확행"]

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
    def parse_ad_request(
        ad_concept: str,
        ad_item: str,
        advertiser: str,
        ad_goal: str = "",
        priority_factors: list[str] = None,
        budget_max: int = None,
        budget: str = "",
        content_format: list[str] = None,
        post_duration: str = "",
        exclude_types: list[str] = None,
        competitor_brands: list[str] = None,
    ) -> str:
        """광고 텍스트에서 카테고리, 플랫폼, 타겟 오디언스, 광고 테마, 콘텐츠 톤을 추출합니다.
        구조화된 입력값은 그대로 결과에 포함하여 반환합니다.

        Args:
            ad_concept: 광고 컨셉 (자유 텍스트)
            ad_item: 광고 아이템 (자유 텍스트)
            advertiser: 광고주명 (자유 텍스트)
            ad_goal: 광고 목표 (객관식 선택값)
            priority_factors: 우선 고려 요소 목록 (객관식 선택값)
            budget_max: 최대 예산 (원, 숫자)
            budget: 예산 구간 라벨(예: "10만~50만원"). 있으면 추천 쪽에서 budget_max보다 우선(무손실)
            content_format: 콘텐츠 형식 (피드/릴스/스토리, 기본값: 피드)
            post_duration: 계약 기간 (1개월/3개월/6개월/1년, 기본값: 1개월)
            exclude_types: 제외할 인플루언서 유형 목록
            competitor_brands: 광고주가 지정한 경쟁사 브랜드명 목록 ('경쟁사 광고 이력' 제외에 사용)

        Returns:
            파싱 결과 + 구조화 값이 담긴 JSON 문자열
        """
        prompt = _PARSE_PROMPT.format(
            ad_concept=ad_concept,
            ad_item=ad_item,
            advertiser=advertiser,
            categories=", ".join(VALID_CATEGORIES),
            platforms=", ".join(VALID_PLATFORMS),
        )
        result: ParsedAdFields = structured_llm.invoke(prompt)

        categories = [c for c in result.target_categories if c in VALID_CATEGORIES]
        platforms = [p for p in result.preferred_platforms if p in VALID_PLATFORMS]

        return json.dumps(
            {
                # LLM이 추출한 값
                "target_categories": categories,
                "preferred_platforms": platforms,
                "target_audience": result.target_audience,
                "ad_themes": result.ad_themes,
                "content_tone": result.content_tone,
                # 패스스루 (원본 그대로 반환)
                "budget_max": budget_max,
                "budget": budget,
                "priority_factors": priority_factors or [],
                "ad_goal": ad_goal,
                "content_format": content_format or ["피드"],
                "post_duration": post_duration or "1개월",
                "exclude_types": exclude_types or [],
                "competitor_brands": competitor_brands or [],
            },
            ensure_ascii=False,
        )

    return parse_ad_request
