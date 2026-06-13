"""Planner 툴.

사용자 자유 텍스트(ad_concept, ad_item, advertiser)에서
target_categories와 preferred_platforms를 LLM structured output으로 추출합니다.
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


_PARSE_PROMPT = """다음 광고 정보를 분석하여 관련 카테고리와 플랫폼을 추출하세요.

광고 컨셉: {ad_concept}
광고 아이템: {ad_item}
광고주: {advertiser}

선택 가능한 카테고리 (해당되는 것만): {categories}
선택 가능한 플랫폼 (해당되는 것만): {platforms}

광고 내용과 관련성이 높은 카테고리와 플랫폼만 선택하세요. 억지로 많이 넣지 마세요."""


def create_parse_ad_request_tool(llm: Any):
    structured_llm = llm.with_structured_output(ParsedAdFields)

    @tool
    def parse_ad_request(ad_concept: str, ad_item: str, advertiser: str) -> str:
        """광고 텍스트에서 관련 카테고리와 선호 플랫폼을 추출합니다.

        Args:
            ad_concept: 광고 컨셉 (자유 텍스트)
            ad_item: 광고 아이템 (자유 텍스트)
            advertiser: 광고주명 (자유 텍스트)

        Returns:
            target_categories와 preferred_platforms가 담긴 JSON 문자열
        """
        prompt = _PARSE_PROMPT.format(
            ad_concept=ad_concept,
            ad_item=ad_item,
            advertiser=advertiser,
            categories=", ".join(VALID_CATEGORIES),
            platforms=", ".join(VALID_PLATFORMS),
        )
        result: ParsedAdFields = structured_llm.invoke(prompt)

        # 유효하지 않은 값 필터링
        categories = [c for c in result.target_categories if c in VALID_CATEGORIES]
        platforms = [p for p in result.preferred_platforms if p in VALID_PLATFORMS]

        return json.dumps(
            {"target_categories": categories, "preferred_platforms": platforms},
            ensure_ascii=False,
        )

    return parse_ad_request
