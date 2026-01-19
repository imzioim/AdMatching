from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from domain.entities.influencer import Influencer


class InfluencerRepositoryPort(ABC):
    """인플루언서 리포지토리 포트"""

    @abstractmethod
    def save(self, influencer: Influencer) -> Influencer:
        """인플루언서 저장"""
        pass

    @abstractmethod
    def find_by_id(self, influencer_id: UUID) -> Optional[Influencer]:
        """ID로 인플루언서 조회"""
        pass

    @abstractmethod
    def find_all(
        self,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[dict] = None,
    ) -> List[Influencer]:
        """모든 인플루언서 조회 (페이지네이션, 필터링)"""
        pass

    @abstractmethod
    def find_by_categories(self, categories: List[str]) -> List[Influencer]:
        """카테고리로 인플루언서 조회"""
        pass

    @abstractmethod
    def find_by_platform(self, platform: str) -> List[Influencer]:
        """플랫폼으로 인플루언서 조회"""
        pass

    @abstractmethod
    def find_by_follower_range(
        self, min_followers: int, max_followers: Optional[int]
    ) -> List[Influencer]:
        """팔로워 범위로 인플루언서 조회"""
        pass

    @abstractmethod
    def find_eligible_for_campaign(
        self,
        categories: List[str],
        platforms: List[str],
        min_followers: int,
        max_followers: Optional[int],
        max_price: float,
    ) -> List[Influencer]:
        """캠페인 조건에 맞는 인플루언서 조회"""
        pass

    @abstractmethod
    def update(self, influencer: Influencer) -> Influencer:
        """인플루언서 업데이트"""
        pass

    @abstractmethod
    def delete(self, influencer_id: UUID) -> bool:
        """인플루언서 삭제 (soft delete)"""
        pass

    @abstractmethod
    def search(self, query: str) -> List[Influencer]:
        """인플루언서 검색"""
        pass

    @abstractmethod
    def count(self, filters: Optional[dict] = None) -> int:
        """인플루언서 수 조회"""
        pass
