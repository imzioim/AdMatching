from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from application.dto.advertiser_dto import (
    CreateAdvertiserDTO,
    UpdateAdvertiserDTO,
    AdvertiserResponseDTO,
)


class AdvertiserUseCases(ABC):
    """광고주 관리 유스케이스 인터페이스"""

    @abstractmethod
    def create_advertiser(self, dto: CreateAdvertiserDTO) -> AdvertiserResponseDTO:
        """광고주 등록"""
        pass

    @abstractmethod
    def get_advertiser(self, advertiser_id: UUID) -> Optional[AdvertiserResponseDTO]:
        """광고주 조회"""
        pass

    @abstractmethod
    def get_all_advertisers(
        self, skip: int = 0, limit: int = 100
    ) -> List[AdvertiserResponseDTO]:
        """광고주 목록 조회"""
        pass

    @abstractmethod
    def update_advertiser(
        self, advertiser_id: UUID, dto: UpdateAdvertiserDTO
    ) -> AdvertiserResponseDTO:
        """광고주 정보 수정"""
        pass

    @abstractmethod
    def delete_advertiser(self, advertiser_id: UUID) -> bool:
        """광고주 삭제 (soft delete)"""
        pass

    @abstractmethod
    def get_advertiser_count(self) -> int:
        """광고주 수 조회"""
        pass
