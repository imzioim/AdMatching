from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from domain.entities.campaign import Campaign
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.value_objects.follower_range import FollowerRange
from domain.enums.platform_type import PlatformType
from application.ports.outbound.campaign_repository_port import CampaignRepositoryPort
from adapters.outbound.persistence.sqlite.database import Database
from adapters.outbound.persistence.sqlite.models import CampaignModel


class SQLiteCampaignRepository(CampaignRepositoryPort):
    """SQLite 캠페인 리포지토리 구현"""

    def __init__(self, database: Database):
        self.database = database

    def _to_entity(self, model: CampaignModel) -> Campaign:
        """모델을 엔티티로 변환"""
        return Campaign(
            id=UUID(model.id),
            advertiser_id=UUID(model.advertiser_id),
            name=model.name,
            description=model.description,
            target_categories=Category.from_list(model.target_categories),
            target_platforms=[
                PlatformType.from_string(p) for p in model.target_platforms
            ],
            budget_per_influencer=Money(
                amount=Decimal(str(model.budget_per_influencer_amount)),
                currency=model.budget_per_influencer_currency,
            ),
            total_budget=Money(
                amount=Decimal(str(model.total_budget_amount)),
                currency=model.total_budget_currency,
            ),
            target_follower_range=FollowerRange(
                min_followers=model.min_followers,
                max_followers=model.max_followers,
            ),
            min_engagement_rate=model.min_engagement_rate,
            start_date=model.start_date.date() if model.start_date else None,
            end_date=model.end_date.date() if model.end_date else None,
            max_influencers=model.max_influencers,
            is_active=model.is_active,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Campaign) -> CampaignModel:
        """엔티티를 모델로 변환"""
        return CampaignModel(
            id=str(entity.id),
            advertiser_id=str(entity.advertiser_id),
            name=entity.name,
            description=entity.description,
            target_categories=entity.category_names,
            target_platforms=entity.platform_names,
            budget_per_influencer_amount=entity.budget_per_influencer.amount,
            budget_per_influencer_currency=entity.budget_per_influencer.currency,
            total_budget_amount=entity.total_budget.amount,
            total_budget_currency=entity.total_budget.currency,
            min_followers=entity.target_follower_range.min_followers,
            max_followers=entity.target_follower_range.max_followers,
            min_engagement_rate=entity.min_engagement_rate,
            start_date=entity.start_date,
            end_date=entity.end_date,
            max_influencers=entity.max_influencers,
            is_active=entity.is_active,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def save(self, campaign: Campaign) -> Campaign:
        """캠페인 저장"""
        with self.database.get_session() as session:
            model = self._to_model(campaign)
            session.add(model)
            session.flush()
            return self._to_entity(model)

    def find_by_id(self, campaign_id: UUID) -> Optional[Campaign]:
        """ID로 캠페인 조회"""
        with self.database.get_session() as session:
            model = (
                session.query(CampaignModel)
                .filter(
                    CampaignModel.id == str(campaign_id),
                    CampaignModel.is_active == True,
                )
                .first()
            )
            return self._to_entity(model) if model else None

    def find_by_advertiser(self, advertiser_id: UUID) -> List[Campaign]:
        """광고주 ID로 캠페인 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(CampaignModel)
                .filter(
                    CampaignModel.advertiser_id == str(advertiser_id),
                    CampaignModel.is_active == True,
                )
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_active(self) -> List[Campaign]:
        """활성 캠페인 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(CampaignModel)
                .filter(CampaignModel.is_active == True)
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_all(self, skip: int = 0, limit: int = 100) -> List[Campaign]:
        """모든 캠페인 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(CampaignModel)
                .filter(CampaignModel.is_active == True)
                .offset(skip)
                .limit(limit)
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_by_categories(self, categories: List[str]) -> List[Campaign]:
        """카테고리로 캠페인 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(CampaignModel)
                .filter(CampaignModel.is_active == True)
                .all()
            )
            categories_lower = [c.lower() for c in categories]
            return [
                self._to_entity(m)
                for m in models
                if any(cat.lower() in categories_lower for cat in m.target_categories)
            ]

    def update(self, campaign: Campaign) -> Campaign:
        """캠페인 업데이트"""
        with self.database.get_session() as session:
            model = (
                session.query(CampaignModel)
                .filter(CampaignModel.id == str(campaign.id))
                .first()
            )
            if model:
                model.name = campaign.name
                model.description = campaign.description
                model.target_categories = campaign.category_names
                model.target_platforms = campaign.platform_names
                model.budget_per_influencer_amount = campaign.budget_per_influencer.amount
                model.budget_per_influencer_currency = (
                    campaign.budget_per_influencer.currency
                )
                model.total_budget_amount = campaign.total_budget.amount
                model.total_budget_currency = campaign.total_budget.currency
                model.min_followers = campaign.target_follower_range.min_followers
                model.max_followers = campaign.target_follower_range.max_followers
                model.min_engagement_rate = campaign.min_engagement_rate
                model.start_date = campaign.start_date
                model.end_date = campaign.end_date
                model.max_influencers = campaign.max_influencers
                model.is_active = campaign.is_active
                model.updated_at = campaign.updated_at
                session.flush()
                return self._to_entity(model)
            raise ValueError(f"Campaign not found: {campaign.id}")

    def delete(self, campaign_id: UUID) -> bool:
        """캠페인 삭제 (soft delete)"""
        with self.database.get_session() as session:
            model = (
                session.query(CampaignModel)
                .filter(CampaignModel.id == str(campaign_id))
                .first()
            )
            if model:
                model.is_active = False
                return True
            return False

    def count(self, advertiser_id: Optional[UUID] = None) -> int:
        """캠페인 수 조회"""
        with self.database.get_session() as session:
            query = session.query(CampaignModel).filter(CampaignModel.is_active == True)
            if advertiser_id:
                query = query.filter(CampaignModel.advertiser_id == str(advertiser_id))
            return query.count()
