from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from domain.entities.campaign import Campaign


class CampaignRepositoryPort(ABC):
    """캠페인 리포지토리 포트"""

    @abstractmethod
    def save(self, campaign: Campaign) -> Campaign:
        """캠페인 저장"""
        pass

    @abstractmethod
    def find_by_id(self, campaign_id: UUID) -> Optional[Campaign]:
        """ID로 캠페인 조회"""
        pass

    @abstractmethod
    def find_by_advertiser(self, advertiser_id: UUID) -> List[Campaign]:
        """광고주 ID로 캠페인 조회"""
        pass

    @abstractmethod
    def find_active(self) -> List[Campaign]:
        """활성 캠페인 조회"""
        pass

    @abstractmethod
    def find_all(self, skip: int = 0, limit: int = 100) -> List[Campaign]:
        """모든 캠페인 조회"""
        pass

    @abstractmethod
    def find_by_categories(self, categories: List[str]) -> List[Campaign]:
        """카테고리로 캠페인 조회"""
        pass

    @abstractmethod
    def update(self, campaign: Campaign) -> Campaign:
        """캠페인 업데이트"""
        pass

    @abstractmethod
    def delete(self, campaign_id: UUID) -> bool:
        """캠페인 삭제 (soft delete)"""
        pass

    @abstractmethod
    def count(self, advertiser_id: Optional[UUID] = None) -> int:
        """캠페인 수 조회"""
        pass
