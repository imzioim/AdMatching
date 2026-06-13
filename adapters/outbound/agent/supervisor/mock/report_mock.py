"""리포트 생성 Agent Mock 툴.

리포트 생성 Agent가 구현되기 전까지 사용하는 Mock입니다.
실제 연결 시 이 파일을 교체하면 됩니다.
"""

from langchain_core.tools import tool


@tool
def call_report_agent(recommendation_result: str, ad_concept: str, ad_item: str, advertiser: str, ad_goal: str) -> str:
    """리포트 생성 Agent를 호출하여 최종 추천 리포트를 반환합니다. (현재 Mock)

    Args:
        recommendation_result: 추천 Agent 결과 JSON 문자열
        ad_concept: 광고 컨셉
        ad_item: 광고 제품/서비스명
        advertiser: 광고주명
        ad_goal: 광고 목표
    """
    return f"""# 인플루언서 매칭 추천 리포트 (Mock)

## 광고 개요
- **광고 컨셉**: {ad_concept}
- **광고 제품/서비스**: {ad_item}
- **광고주**: {advertiser}
- **광고 목표**: {ad_goal}

## 추천 결과
{recommendation_result}

---
> ⚠️ 현재 Mock 리포트입니다. 리포트 생성 Agent 연결 후 실제 리포트로 교체됩니다.
"""
