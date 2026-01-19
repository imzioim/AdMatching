from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from domain.entities.campaign import Campaign
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.value_objects.follower_range import FollowerRange
from domain.enums.platform_type import PlatformType
from application.ports.inbound.campaign_use_cases import CampaignUseCases
from application.ports.outbound.campaign_repository_port import CampaignRepositoryPort
from application.ports.outbound.advertiser_repository_port import AdvertiserRepositoryPort
from application.dto.campaign_dto import (
    CreateCampaignDTO,
    UpdateCampaignDTO,
    CampaignResponseDTO,
)


class CampaignService(CampaignUseCases):
    """캠페인 서비스 구현"""

    def __init__(
        self,
        campaign_repo: CampaignRepositoryPort,
        advertiser_repo: AdvertiserRepositoryPort,
    ):
        self.campaign_repo = campaign_repo
        self.advertiser_repo = advertiser_repo

    def create_campaign(self, dto: CreateCampaignDTO) -> CampaignResponseDTO:
        """캠페인 생성"""
        # 광고주 존재 확인
        advertiser = self.advertiser_repo.find_by_id(UUID(dto.advertiser_id))
        if not advertiser:
            raise ValueError(f"Advertiser not found: {dto.advertiser_id}")

        campaign = Campaign.create(
            advertiser_id=UUID(dto.advertiser_id),
            name=dto.name,
            description=dto.description,
            target_categories=dto.target_categories,
            target_platforms=dto.target_platforms,
            budget_per_influencer=dto.budget_per_influencer,
            total_budget=dto.total_budget,
            min_followers=dto.min_followers,
            max_followers=dto.max_followers,
            currency=dto.currency,
            min_engagement_rate=dto.min_engagement_rate,
            start_date=dto.start_date,
            end_date=dto.end_date,
            max_influencers=dto.max_influencers,
        )
        saved = self.campaign_repo.save(campaign)
        return CampaignResponseDTO.from_entity(saved)

    def get_campaign(self, campaign_id: UUID) -> Optional[CampaignResponseDTO]:
        """캠페인 조회"""
        campaign = self.campaign_repo.find_by_id(campaign_id)
        if campaign:
            return CampaignResponseDTO.from_entity(campaign)
        return None

    def get_campaigns_by_advertiser(
        self, advertiser_id: UUID
    ) -> List[CampaignResponseDTO]:
        """광고주별 캠페인 조회"""
        campaigns = self.campaign_repo.find_by_advertiser(advertiser_id)
        return [CampaignResponseDTO.from_entity(c) for c in campaigns]

    def get_active_campaigns(self) -> List[CampaignResponseDTO]:
        """활성 캠페인 조회"""
        campaigns = self.campaign_repo.find_active()
        return [CampaignResponseDTO.from_entity(c) for c in campaigns]

    def get_all_campaigns(
        self, skip: int = 0, limit: int = 100
    ) -> List[CampaignResponseDTO]:
        """모든 캠페인 조회"""
        campaigns = self.campaign_repo.find_all(skip=skip, limit=limit)
        return [CampaignResponseDTO.from_entity(c) for c in campaigns]

    def update_campaign(
        self, campaign_id: UUID, dto: UpdateCampaignDTO
    ) -> CampaignResponseDTO:
        """캠페인 수정"""
        campaign = self.campaign_repo.find_by_id(campaign_id)
        if not campaign:
            raise ValueError(f"Campaign not found: {campaign_id}")

        # 업데이트할 필드만 적용
        if dto.name is not None:
            campaign.name = dto.name
        if dto.description is not None:
            campaign.description = dto.description
        if dto.target_categories is not None:
            campaign.target_categories = Category.from_list(dto.target_categories)
        if dto.target_platforms is not None:
            campaign.target_platforms = [
                PlatformType.from_string(p) for p in dto.target_platforms
            ]
        if dto.budget_per_influencer is not None:
            currency = (
                dto.currency
                if dto.currency
                else campaign.budget_per_influencer.currency
            )
            campaign.budget_per_influencer = Money(
                amount=Decimal(str(dto.budget_per_influencer)), currency=currency
            )
        if dto.total_budget is not None:
            currency = (
                dto.currency if dto.currency else campaign.total_budget.currency
            )
            campaign.total_budget = Money(
                amount=Decimal(str(dto.total_budget)), currency=currency
            )
        if dto.min_followers is not None or dto.max_followers is not None:
            min_f = (
                dto.min_followers
                if dto.min_followers is not None
                else campaign.target_follower_range.min_followers
            )
            max_f = (
                dto.max_followers
                if dto.max_followers is not None
                else campaign.target_follower_range.max_followers
            )
            campaign.target_follower_range = FollowerRange(
                min_followers=min_f, max_followers=max_f
            )
        if dto.min_engagement_rate is not None:
            campaign.min_engagement_rate = dto.min_engagement_rate
        if dto.start_date is not None:
            campaign.start_date = dto.start_date
        if dto.end_date is not None:
            campaign.end_date = dto.end_date
        if dto.max_influencers is not None:
            campaign.max_influencers = dto.max_influencers
        if dto.is_active is not None:
            campaign.is_active = dto.is_active

        campaign.update()  # updated_at 갱신
        updated = self.campaign_repo.update(campaign)
        return CampaignResponseDTO.from_entity(updated)

    def delete_campaign(self, campaign_id: UUID) -> bool:
        """캠페인 삭제 (soft delete)"""
        return self.campaign_repo.delete(campaign_id)

    def get_campaign_count(self, advertiser_id: Optional[UUID] = None) -> int:
        """캠페인 수 조회"""
        return self.campaign_repo.count(advertiser_id)
