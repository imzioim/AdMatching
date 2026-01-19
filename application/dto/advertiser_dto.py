from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from domain.entities.advertiser import Advertiser


@dataclass
class CreateAdvertiserDTO:
    """광고주 생성 DTO"""

    company_name: str
    contact_name: str
    email: str
    industry: str
    total_budget: float
    currency: str = "KRW"
    description: Optional[str] = None
    website: Optional[str] = None


@dataclass
class UpdateAdvertiserDTO:
    """광고주 수정 DTO"""

    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[str] = None
    industry: Optional[str] = None
    total_budget: Optional[float] = None
    currency: Optional[str] = None
    description: Optional[str] = None
    website: Optional[str] = None


@dataclass
class AdvertiserResponseDTO:
    """광고주 응답 DTO"""

    id: str
    company_name: str
    contact_name: str
    email: str
    industry: str
    total_budget: float
    currency: str
    description: Optional[str]
    website: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, entity: Advertiser) -> "AdvertiserResponseDTO":
        """엔티티에서 DTO 생성"""
        return cls(
            id=str(entity.id),
            company_name=entity.company_name,
            contact_name=entity.contact_name,
            email=entity.email,
            industry=entity.industry_name,
            total_budget=float(entity.total_budget.amount),
            currency=entity.total_budget.currency,
            description=entity.description,
            website=entity.website,
            is_active=entity.is_active,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def to_dict(self) -> dict:
        """딕셔너리로 변환"""
        return {
            "id": self.id,
            "company_name": self.company_name,
            "contact_name": self.contact_name,
            "email": self.email,
            "industry": self.industry,
            "total_budget": self.total_budget,
            "currency": self.currency,
            "description": self.description,
            "website": self.website,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
