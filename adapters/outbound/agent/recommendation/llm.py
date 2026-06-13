"""Step 5·6의 외부 의존성 포트 (LLM 분석 / 웹검색).

repository와 동일하게 포트로 추상화해서, 결정론적 Fake(mocks)로 테스트하고
실제 어댑터(langchain_llm)는 thin하게 교체한다. 노드는 이 포트에만 의존한다.
"""

from abc import ABC, abstractmethod

from adapters.outbound.agent.recommendation.read_model import InfluencerProfile
from adapters.outbound.agent.recommendation.state import CampaignInput


class LLMAnalysisClient(ABC):
    """Step 5·6의 LLM 분석 포트. 각 메서드는 해당 분석의 JSON 결과(dict)를 반환한다."""

    @abstractmethod
    def analyze_tone(self, profile: InfluencerProfile, campaign: CampaignInput) -> dict:
        """콘텐츠 톤 & 스타일 분석 (ToneAnalysis 필드)."""
        raise NotImplementedError

    @abstractmethod
    def analyze_creative(self, profile: InfluencerProfile, campaign: CampaignInput) -> dict:
        """광고 크리에이티브 스타일 분석 (CreativeAnalysis 필드)."""
        raise NotImplementedError

    @abstractmethod
    def analyze_reputation(self, screen_name: str, search_results: list[str]) -> dict:
        """실시간 평판 리스크 분석 (ReputationRisk 핵심 필드)."""
        raise NotImplementedError

    @abstractmethod
    def analyze_legal(
        self, profile: InfluencerProfile, campaign: CampaignInput, search_results: list[str]
    ) -> dict:
        """광고 법규 리스크 분석 (LegalRisk 필드)."""
        raise NotImplementedError


class WebSearchClient(ABC):
    """Step 6의 웹검색 포트."""

    @abstractmethod
    def reputation_search(self, screen_name: str) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def legal_search(self, screen_name: str, product: str) -> list[str]:
        raise NotImplementedError
