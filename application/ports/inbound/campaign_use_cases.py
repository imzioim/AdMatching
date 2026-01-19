from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from application.dto.campaign_dto import (
    CreateCampaignDTO,
    UpdateCampaignDTO,
    CampaignResponseDTO,
)


class CampaignUseCases(ABC):
    """캠페인 관리 유스케이스 인터페이스"""

    @abstractmethod
    def create_campaign(self, dto: CreateCampaignDTO) -> CampaignResponseDTO:
        """캠페인 생성"""
        pass

    @abstractmethod
    def get_campaign(self, campaign_id: UUID) -> Optional[CampaignResponseDTO]:
        """캠페인 조회"""
        pass

    @abstractmethod
    def get_campaigns_by_advertiser(
        self, advertiser_id: UUID
    ) -> List[CampaignResponseDTO]:
        """광고주별 캠페인 조회"""
        pass

    @abstractmethod
    def get_active_campaigns(self) -> List[CampaignResponseDTO]:
        """활성 캠페인 조회"""
        pass

    @abstractmethod
    def get_all_campaigns(
        self, skip: int = 0, limit: int = 100
    ) -> List[CampaignResponseDTO]:
        """모든 캠페인 조회"""
        pass

    @abstractmethod
    def update_campaign(
        self, campaign_id: UUID, dto: UpdateCampaignDTO
    ) -> CampaignResponseDTO:
        """캠페인 수정"""
        pass

    @abstractmethod
    def delete_campaign(self, campaign_id: UUID) -> bool:
        """캠페인 삭제 (soft delete)"""
        pass

    @abstractmethod
    def get_campaign_count(self, advertiser_id: Optional[UUID] = None) -> int:
        """캠페인 수 조회"""
        pass
