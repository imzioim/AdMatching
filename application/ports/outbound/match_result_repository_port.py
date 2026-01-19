from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from domain.entities.match_result import MatchResult


class MatchResultRepositoryPort(ABC):
    """매칭 결과 리포지토리 포트"""

    @abstractmethod
    def save(self, match_result: MatchResult) -> MatchResult:
        """매칭 결과 저장"""
        pass

    @abstractmethod
    def find_by_id(self, match_id: UUID) -> Optional[MatchResult]:
        """ID로 매칭 결과 조회"""
        pass

    @abstractmethod
    def find_by_campaign(self, campaign_id: UUID) -> List[MatchResult]:
        """캠페인 ID로 매칭 결과 조회"""
        pass

    @abstractmethod
    def find_by_influencer(self, influencer_id: UUID) -> List[MatchResult]:
        """인플루언서 ID로 매칭 결과 조회"""
        pass

    @abstractmethod
    def find_by_campaign_and_influencer(
        self, campaign_id: UUID, influencer_id: UUID
    ) -> Optional[MatchResult]:
        """캠페인 ID와 인플루언서 ID로 매칭 결과 조회"""
        pass

    @abstractmethod
    def find_pending_by_campaign(self, campaign_id: UUID) -> List[MatchResult]:
        """캠페인의 대기 중인 매칭 결과 조회"""
        pass

    @abstractmethod
    def find_accepted_by_campaign(self, campaign_id: UUID) -> List[MatchResult]:
        """캠페인의 수락된 매칭 결과 조회"""
        pass

    @abstractmethod
    def update(self, match_result: MatchResult) -> MatchResult:
        """매칭 결과 업데이트"""
        pass

    @abstractmethod
    def delete_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인의 모든 매칭 결과 삭제"""
        pass

    @abstractmethod
    def count_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인의 매칭 결과 수 조회"""
        pass

    @abstractmethod
    def count_accepted_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인의 수락된 매칭 결과 수 조회"""
        pass
