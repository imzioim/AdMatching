"""인플루언서 뉴스/화제성 조회 에이전트 툴

DuckDuckGo 웹 검색으로 인플루언서의 최근 뉴스, 논란, 화제성을 수집하고
LLM이 광고 모델 적합도 관점에서 평판 요약을 제공합니다.
"""

import json
import re

from langchain_core.tools import tool


@tool
def search_influencer_reputation(influencer_name: str) -> str:
    """인플루언서의 최근 뉴스와 화제성을 웹에서 검색하고 분석합니다.

    광고 모델 선정 전 리스크 점검 및 화제성 확인에 사용하세요.
    논란이 있거나 최근 부정적인 뉴스가 있는 인플루언서를 필터링하고,
    긍정적으로 화제가 되고 있는 인플루언서를 우선 추천하는 데 도움이 됩니다.

    Args:
        influencer_name: 인플루언서 이름 (예: "김소영", "박지수")

    Returns:
        평판 분석 결과 - 긍정/부정 뉴스, 최근 화제, 광고 모델 적합도 점수 (JSON 형식)
    """
    try:
        from ddgs import DDGS
    except ImportError:
        return json.dumps({
            "error": "ddgs 패키지가 설치되지 않았습니다. "
                     "uv pip install ddgs 를 실행하세요."
        }, ensure_ascii=False)

    from llama_index.core import Settings as LlamaSettings

    # 1. DuckDuckGo 검색 (논란, 화제, 최근 뉴스 3가지 쿼리)
    search_queries = [
        f"{influencer_name} 최근 뉴스",
        f"{influencer_name} 논란",
        f"{influencer_name} 화제",
    ]

    raw_results = []
    try:
        with DDGS() as ddgs:
            for q in search_queries:
                hits = list(ddgs.text(q, region="kr-kr", max_results=3))
                for h in hits:
                    title = h.get("title", "")
                    body = h.get("body", "")[:120]  # 본문 120자로 잘라 프롬프트 단축
                    raw_results.append(f"[{title}] {body}")
    except Exception as e:
        return json.dumps({
            "influencer_name": influencer_name,
            "status": "search_error",
            "message": f"웹 검색 오류: {str(e)}",
        }, ensure_ascii=False)

    if not raw_results:
        return json.dumps({
            "influencer_name": influencer_name,
            "status": "no_results",
            "message": "검색 결과가 없습니다. 인플루언서 이름을 확인하세요.",
        }, ensure_ascii=False)

    # 2. LLM으로 평판 분석 (최대 4개만 사용해 프롬프트 길이 제한)
    context = "\n".join(f"{i+1}. {r}" for i, r in enumerate(raw_results[:4]))
    prompt = (
        f"다음은 인플루언서 '{influencer_name}'에 대한 최근 뉴스 및 웹 검색 결과입니다.\n\n"
        f"{context}\n\n"
        f"위 정보를 바탕으로 아래 JSON 형식으로만 간결하게 답하세요 (각 항목 최대 20자, 다른 텍스트 없이):\n"
        f"{{\n"
        f'  "influencer_name": "{influencer_name}",\n'
        f'  "positive_news": ["긍정 항목"],\n'
        f'  "negative_news": ["부정/논란 항목"],\n'
        f'  "recent_highlights": ["최근 활동 1~2개"],\n'
        f'  "reputation_score": 7,\n'
        f'  "score_reason": "한 문장 이유",\n'
        f'  "ad_recommendation": "추천/비추천 + 한 문장 이유"\n'
        f"}}"
    )

    try:
        llm_response = str(LlamaSettings.llm.complete(prompt)).strip()

        # JSON 블록 추출 (LLM이 마크다운 코드블록으로 감쌀 수 있음)
        json_match = re.search(r"\{[\s\S]*\}", llm_response)
        if json_match:
            parsed = json.loads(json_match.group())
            return json.dumps(parsed, ensure_ascii=False, indent=2)
        else:
            # 파싱 실패 시 원문 반환
            return json.dumps({
                "influencer_name": influencer_name,
                "raw_analysis": llm_response,
                "status": "parse_warning",
            }, ensure_ascii=False, indent=2)

    except Exception as e:
        return json.dumps({
            "influencer_name": influencer_name,
            "status": "analysis_error",
            "message": f"LLM 분석 오류: {str(e)}",
            "raw_news_count": len(raw_results),
        }, ensure_ascii=False)


REPUTATION_TOOLS = [search_influencer_reputation]
