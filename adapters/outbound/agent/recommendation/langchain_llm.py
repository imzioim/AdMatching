"""실제 LLM/웹검색 어댑터 (runtime 필요).

recommend(brief, repo, llm=..., search=...) 로 주입하면 Fake 대신 실제 분석을 한다.
- LangChainLLMAnalysisClient: .env provider(Ollama/Anthropic) langchain ChatModel 사용
- DuckDuckGoSearchClient: duckduckgo-search 사용

스모크 테스트는 Fake로 돌리므로 이 모듈은 런타임(Ollama 구동/네트워크)이 있을 때만 사용한다.
의존 패키지는 메서드 내부에서 lazy import 한다.
"""

import json
import re

from adapters.outbound.agent.recommendation import prompts
from adapters.outbound.agent.recommendation.llm import LLMAnalysisClient, WebSearchClient


def _parse_json(text: str) -> dict:
    """코드펜스를 제거하고 가장 바깥 JSON 객체를 파싱."""
    cleaned = re.sub(r"```(?:json)?|```", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("JSON 객체를 찾을 수 없음")
    return json.loads(cleaned[start : end + 1])


class LangChainLLMAnalysisClient(LLMAnalysisClient):
    """langchain ChatModel(invoke(str) -> AIMessage)을 감싼 실제 LLM 어댑터."""

    def __init__(self, llm, retries: int = 2):
        self._llm = llm
        self._retries = retries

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

    def analyze_tone(self, profile, campaign) -> dict:
        return self._invoke_json(prompts.tone_prompt(
            profile.screen_name, profile.profile_bio, list(profile.top_hashtags),
            campaign["product"], campaign.get("brand_tone"),
        ))

    def analyze_creative(self, profile, campaign) -> dict:
        # 광고 캡션/해시태그는 Phase 4 read_model 확장 시 채워짐 (현재는 빈 값)
        return self._invoke_json(prompts.creative_prompt(
            profile.screen_name, [], [], campaign["product"], campaign.get("brand_tone"),
        ))

    def analyze_reputation(self, screen_name, search_results) -> dict:
        return self._invoke_json(prompts.reputation_prompt(screen_name, search_results))

    def analyze_legal(self, profile, campaign, search_results) -> dict:
        return self._invoke_json(prompts.legal_prompt(
            profile.screen_name, campaign["product"], search_results, [],
        ))


class DuckDuckGoSearchClient(WebSearchClient):
    """duckduckgo-search 기반 실제 검색 어댑터."""

    def __init__(self, max_results: int = 5):
        self._max = max_results

    def _search(self, query: str) -> list[str]:
        from duckduckgo_search import DDGS

        with DDGS() as ddgs:
            return [r.get("body", "") for r in ddgs.text(query, max_results=self._max)]

    def reputation_search(self, screen_name: str) -> list[str]:
        results: list[str] = []
        for q in (f"{screen_name} 논란", f"{screen_name} 사건", f"{screen_name} 최근"):
            results += self._search(q)
        return results

    def legal_search(self, screen_name: str, product: str) -> list[str]:
        return self._search(f"{screen_name} 뒷광고") + self._search(f"{product} 인플루언서 광고 규정")
