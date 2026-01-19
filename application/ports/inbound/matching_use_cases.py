from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from application.dto.match_dto import MatchResultResponseDTO


class MatchingUseCases(ABC):
    """매칭 유스케이스 인터페이스"""

    @abstractmethod
    def find_matches_for_campaign(
        self,
        campaign_id: UUID,
        max_results: int = 10,
    ) -> List[MatchResultResponseDTO]:
        """캠페인에 적합한 인플루언서 매칭"""
        pass

    @abstractmethod
    def find_campaigns_for_influencer(
        self,
        influencer_id: UUID,
        max_results: int = 10,
    ) -> List[MatchResultResponseDTO]:
        """인플루언서에게 적합한 캠페인 매칭"""
        pass

    @abstractmethod
    def get_match_result(self, match_id: UUID) -> Optional[MatchResultResponseDTO]:
        """매칭 결과 조회"""
        pass

    @abstractmethod
    def get_match_history(
        self,
        campaign_id: Optional[UUID] = None,
        influencer_id: Optional[UUID] = None,
    ) -> List[MatchResultResponseDTO]:
        """매칭 히스토리 조회"""
        pass

    @abstractmethod
    def accept_match(self, match_id: UUID) -> MatchResultResponseDTO:
        """매칭 수락"""
        pass

    @abstractmethod
    def reject_match(self, match_id: UUID) -> MatchResultResponseDTO:
        """매칭 거절"""
        pass

    @abstractmethod
    def get_match_count_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인별 매칭 수 조회"""
        pass

    @abstractmethod
    def get_accepted_count_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인별 수락된 매칭 수 조회"""
        pass
