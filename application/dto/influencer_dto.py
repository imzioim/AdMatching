from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID

from domain.entities.influencer import Influencer


@dataclass
class CreateInfluencerDTO:
    """인플루언서 생성 DTO"""

    name: str
    email: str
    categories: List[str]
    platforms: Dict[str, int]  # platform_name -> follower_count
    base_price: float
    currency: str = "KRW"
    description: Optional[str] = None
    engagement_rate: Optional[float] = None


@dataclass
class UpdateInfluencerDTO:
    """인플루언서 수정 DTO"""

    name: Optional[str] = None
    email: Optional[str] = None
    categories: Optional[List[str]] = None
    platforms: Optional[Dict[str, int]] = None
    base_price: Optional[float] = None
    currency: Optional[str] = None
    description: Optional[str] = None
    engagement_rate: Optional[float] = None


@dataclass
class InfluencerResponseDTO:
    """인플루언서 응답 DTO"""

    id: str
    name: str
    email: str
    categories: List[str]
    platforms: Dict[str, int]
    base_price: float
    currency: str
    total_followers: int
    primary_platform: str
    primary_platform_followers: int
    description: Optional[str]
    engagement_rate: Optional[float]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, entity: Influencer) -> "InfluencerResponseDTO":
        """엔티티에서 DTO 생성"""
        primary_platform, primary_followers = entity.primary_platform
        return cls(
            id=str(entity.id),
            name=entity.name,
            email=entity.email,
            categories=entity.category_names,
            platforms=entity.platform_dict,
            base_price=float(entity.base_price.amount),
            currency=entity.base_price.currency,
            total_followers=entity.total_followers,
            primary_platform=primary_platform.value,
            primary_platform_followers=primary_followers,
            description=entity.description,
            engagement_rate=entity.engagement_rate,
            is_active=entity.is_active,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def to_dict(self) -> dict:
        """딕셔너리로 변환"""
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "categories": self.categories,
            "platforms": self.platforms,
            "base_price": self.base_price,
            "currency": self.currency,
            "total_followers": self.total_followers,
            "primary_platform": self.primary_platform,
            "primary_platform_followers": self.primary_platform_followers,
            "description": self.description,
            "engagement_rate": self.engagement_rate,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
