from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

from domain.entities.influencer import Influencer
from domain.entities.campaign import Campaign
from domain.entities.match_result import MatchScore


@dataclass
class LLMMatchingRequest:
    """LLM 매칭 요청 데이터"""

    campaign: Campaign
    influencer: Influencer
    pre_calculated_score: MatchScore


@dataclass
class LLMMatchingResponse:
    """LLM 매칭 응답 데이터"""

    recommendation: str
    analysis: str
    strengths: List[str]
    considerations: List[str]
    adjusted_score: Optional[MatchScore] = None


class LLMServicePort(ABC):
    """LLM 서비스 포트"""

    @abstractmethod
    def analyze_match(self, request: LLMMatchingRequest) -> LLMMatchingResponse:
        """단일 매칭 분석"""
        pass

    @abstractmethod
    def batch_analyze_matches(
        self, requests: List[LLMMatchingRequest]
    ) -> List[LLMMatchingResponse]:
        """배치 매칭 분석"""
        pass

    @abstractmethod
    def generate_recommendation_summary(
        self,
        campaign: Campaign,
        top_matches: List[tuple[Influencer, MatchScore]],
    ) -> str:
        """전체 추천 요약 생성"""
        pass
