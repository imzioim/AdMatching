from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from domain.entities.advertiser import Advertiser


class AdvertiserRepositoryPort(ABC):
    """광고주 리포지토리 포트"""

    @abstractmethod
    def save(self, advertiser: Advertiser) -> Advertiser:
        """광고주 저장"""
        pass

    @abstractmethod
    def find_by_id(self, advertiser_id: UUID) -> Optional[Advertiser]:
        """ID로 광고주 조회"""
        pass

    @abstractmethod
    def find_all(self, skip: int = 0, limit: int = 100) -> List[Advertiser]:
        """모든 광고주 조회"""
        pass

    @abstractmethod
    def find_by_industry(self, industry: str) -> List[Advertiser]:
        """산업군으로 광고주 조회"""
        pass

    @abstractmethod
    def find_by_email(self, email: str) -> Optional[Advertiser]:
        """이메일로 광고주 조회"""
        pass

    @abstractmethod
    def update(self, advertiser: Advertiser) -> Advertiser:
        """광고주 업데이트"""
        pass

    @abstractmethod
    def delete(self, advertiser_id: UUID) -> bool:
        """광고주 삭제 (soft delete)"""
        pass

    @abstractmethod
    def count(self) -> int:
        """광고주 수 조회"""
        pass
