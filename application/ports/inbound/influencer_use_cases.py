from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from application.dto.influencer_dto import (
    CreateInfluencerDTO,
    UpdateInfluencerDTO,
    InfluencerResponseDTO,
)


class InfluencerUseCases(ABC):
    """인플루언서 관리 유스케이스 인터페이스"""

    @abstractmethod
    def create_influencer(self, dto: CreateInfluencerDTO) -> InfluencerResponseDTO:
        """인플루언서 등록"""
        pass

    @abstractmethod
    def get_influencer(self, influencer_id: UUID) -> Optional[InfluencerResponseDTO]:
        """인플루언서 조회"""
        pass

    @abstractmethod
    def get_all_influencers(
        self,
        skip: int = 0,
        limit: int = 100,
        category: Optional[str] = None,
        platform: Optional[str] = None,
        min_followers: Optional[int] = None,
        max_followers: Optional[int] = None,
    ) -> List[InfluencerResponseDTO]:
        """인플루언서 목록 조회 (필터링)"""
        pass

    @abstractmethod
    def update_influencer(
        self, influencer_id: UUID, dto: UpdateInfluencerDTO
    ) -> InfluencerResponseDTO:
        """인플루언서 정보 수정"""
        pass

    @abstractmethod
    def delete_influencer(self, influencer_id: UUID) -> bool:
        """인플루언서 삭제 (soft delete)"""
        pass

    @abstractmethod
    def search_influencers(self, query: str) -> List[InfluencerResponseDTO]:
        """인플루언서 검색"""
        pass

    @abstractmethod
    def get_influencer_count(self) -> int:
        """인플루언서 수 조회"""
        pass
