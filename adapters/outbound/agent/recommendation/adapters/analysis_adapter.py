"""실제 LLM/웹검색 어댑터 (runtime 필요).

create_recommendation_agent가 기본으로 주입하는 실제 구현. 테스트는 대신 mocks의
Fake(FakeLLMAnalysisClient/FakeWebSearchClient)를 llm_client/search_client 인자로 주입해
LLM·네트워크 없이 분석 로직을 돌린다.
- LangChainLLMAnalysisClient: .env provider(Ollama/OpenAI/Anthropic) langchain ChatModel 사용
- DuckDuckGoSearchClient: duckduckgo-search 사용

이 모듈은 런타임(Ollama 구동/네트워크)이 있을 때만 사용한다(Fake 경로는 import하지 않는다).
의존 패키지는 메서드 내부에서 lazy import 한다.
"""

import json
import re

from adapters.outbound.agent.recommendation.adapters import analysis_prompts
from adapters.outbound.agent.recommendation.ports.analysis_port import LLMAnalysisClient, WebSearchClient


def _parse_json(text: str) -> dict:
    """코드펜스를 제거하고 가장 바깥 JSON 객체를 파싱."""
    cleaned = re.sub(r"```(?:json)?|```", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("JSON 객체를 찾을 수 없음")
    return json.loads(cleaned[start : end + 1])


class LangChainLLMAnalysisClient(LLMAnalysisClient):
    """langchain ChatModel(invoke(str) -> AIMessage)을 감싼 실제 LLM 어댑터."""

    # 생성자: 감쌀 langchain ChatModel과 JSON 파싱 실패 시 재시도 횟수를 받아 보관한다.
    def __init__(self, llm, retries: int = 2):
        self._llm = llm
        self._retries = retries

    # 내부 공용 엔진: 프롬프트를 LLM에 보내고 응답에서 JSON dict를 파싱한다(실패 시 재시도).
    def _invoke_json(self, prompt: str) -> dict:
        last_err: Exception | None = None
        for attempt in range(self._retries + 1):
            # 재시도부터는 더 엄격한 지시를 덧붙여 '다른 방법으로' 한 번 더 시도한다.
            p = prompt if attempt == 0 else (
                prompt + "\n\n중요: 코드펜스/설명 없이 유효한 JSON 객체 하나만 출력해."
            )
            resp = self._llm.invoke(p)
            content = getattr(resp, "content", resp)
            try:
                return _parse_json(content if isinstance(content, str) else str(content))
            except (ValueError, json.JSONDecodeError) as e:
                last_err = e
        raise ValueError(f"LLM JSON 파싱 실패: {last_err}")

    # 콘텐츠 톤·스타일이 캠페인/브랜드와 맞는지 분석한다(ToneAnalysis dict).
    def analyze_tone(self, profile, campaign) -> dict:
        return self._invoke_json(analysis_prompts.tone_prompt(
            profile.screen_name, profile.profile_bio, list(profile.top_hashtags),
            campaign["product"], campaign.get("brand_tone"),
        ))

    # 광고 크리에이티브(표현) 스타일이 캠페인과 맞는지 분석한다(CreativeAnalysis dict).
    def analyze_creative(self, profile, campaign) -> dict:
        # 광고 캡션/해시태그는 추후 influencer_profile 확장 시 채워짐 (현재는 빈 값)
        return self._invoke_json(analysis_prompts.creative_prompt(
            profile.screen_name, [], [], campaign["product"], campaign.get("brand_tone"),
        ))

    # 웹검색 결과를 바탕으로 실시간 평판 리스크를 분석한다(ReputationRisk dict).
    def analyze_reputation(self, screen_name, search_results) -> dict:
        return self._invoke_json(analysis_prompts.reputation_prompt(screen_name, search_results))

    # 웹검색 결과를 바탕으로 광고 법규(뒷광고 등) 리스크를 분석한다(LegalRisk dict).
    def analyze_legal(self, profile, campaign, search_results) -> dict:
        return self._invoke_json(analysis_prompts.legal_prompt(
            profile.screen_name, campaign["product"], search_results, [],
        ))


class DuckDuckGoSearchClient(WebSearchClient):
    """duckduckgo-search 기반 실제 검색 어댑터."""

    # 생성자: 쿼리당 가져올 검색 결과 최대 개수를 받아 보관한다.
    def __init__(self, max_results: int = 5):
        self._max = max_results

    # 내부 공용 엔진: DuckDuckGo에 쿼리를 던져 결과 본문(body) 텍스트 리스트를 반환한다.
    def _search(self, query: str) -> list[str]:
        from duckduckgo_search import DDGS

        with DDGS() as ddgs:
            return [r.get("body", "") for r in ddgs.text(query, max_results=self._max)]

    # 평판 리스크용: 계정명으로 논란·사건·최근 이슈를 검색해 결과를 합쳐 반환한다.
    def reputation_search(self, screen_name: str) -> list[str]:
        results: list[str] = []
        for q in (f"{screen_name} 논란", f"{screen_name} 사건", f"{screen_name} 최근"):
            results += self._search(q)
        return results

    # 법규 리스크용: 계정의 뒷광고 이력과 제품군 광고 규정을 검색해 결과를 합쳐 반환한다.
    def legal_search(self, screen_name: str, product: str) -> list[str]:
        return self._search(f"{screen_name} 뒷광고") + self._search(f"{product} 인플루언서 광고 규정")
