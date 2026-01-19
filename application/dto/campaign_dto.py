from dataclasses import dataclass
from datetime import datetime, date
from typing import List, Optional

from domain.entities.campaign import Campaign


@dataclass
class CreateCampaignDTO:
    """캠페인 생성 DTO"""

    advertiser_id: str
    name: str
    description: str
    target_categories: List[str]
    target_platforms: List[str]
    budget_per_influencer: float
    total_budget: float
    min_followers: int
    max_followers: Optional[int] = None
    currency: str = "KRW"
    min_engagement_rate: Optional[float] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    max_influencers: int = 10


@dataclass
class UpdateCampaignDTO:
    """캠페인 수정 DTO"""

    name: Optional[str] = None
    description: Optional[str] = None
    target_categories: Optional[List[str]] = None
    target_platforms: Optional[List[str]] = None
    budget_per_influencer: Optional[float] = None
    total_budget: Optional[float] = None
    min_followers: Optional[int] = None
    max_followers: Optional[int] = None
    currency: Optional[str] = None
    min_engagement_rate: Optional[float] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    max_influencers: Optional[int] = None
    is_active: Optional[bool] = None


@dataclass
class CampaignResponseDTO:
    """캠페인 응답 DTO"""

    id: str
    advertiser_id: str
    name: str
    description: str
    target_categories: List[str]
    target_platforms: List[str]
    budget_per_influencer: float
    total_budget: float
    currency: str
    min_followers: int
    max_followers: Optional[int]
    follower_range_display: str
    min_engagement_rate: Optional[float]
    start_date: Optional[date]
    end_date: Optional[date]
    max_influencers: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, entity: Campaign) -> "CampaignResponseDTO":
        """엔티티에서 DTO 생성"""
        return cls(
            id=str(entity.id),
            advertiser_id=str(entity.advertiser_id),
            name=entity.name,
            description=entity.description,
            target_categories=entity.category_names,
            target_platforms=entity.platform_names,
            budget_per_influencer=float(entity.budget_per_influencer.amount),
            total_budget=float(entity.total_budget.amount),
            currency=entity.budget_per_influencer.currency,
            min_followers=entity.target_follower_range.min_followers,
            max_followers=entity.target_follower_range.max_followers,
            follower_range_display=entity.target_follower_range.format(),
            min_engagement_rate=entity.min_engagement_rate,
            start_date=entity.start_date,
            end_date=entity.end_date,
            max_influencers=entity.max_influencers,
            is_active=entity.is_active,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def to_dict(self) -> dict:
        """딕셔너리로 변환"""
        return {
            "id": self.id,
            "advertiser_id": self.advertiser_id,
            "name": self.name,
            "description": self.description,
            "target_categories": self.target_categories,
            "target_platforms": self.target_platforms,
            "budget_per_influencer": self.budget_per_influencer,
            "total_budget": self.total_budget,
            "currency": self.currency,
            "min_followers": self.min_followers,
            "max_followers": self.max_followers,
            "follower_range_display": self.follower_range_display,
            "min_engagement_rate": self.min_engagement_rate,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "max_influencers": self.max_influencers,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
