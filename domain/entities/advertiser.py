from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4
from decimal import Decimal

from domain.value_objects.category import Category
from domain.value_objects.money import Money


@dataclass
class Advertiser:
    """광고주 엔티티"""

    id: UUID
    company_name: str
    contact_name: str
    email: str
    industry: Category
    total_budget: Money
    description: Optional[str] = None
    website: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True

    @classmethod
    def create(
        cls,
        company_name: str,
        contact_name: str,
        email: str,
        industry: str,
        total_budget: float,
        currency: str = "KRW",
        description: Optional[str] = None,
        website: Optional[str] = None,
    ) -> "Advertiser":
        """팩토리 메서드"""
        return cls(
            id=uuid4(),
            company_name=company_name,
            contact_name=contact_name,
            email=email,
            industry=Category(name=industry),
            total_budget=Money(amount=Decimal(str(total_budget)), currency=currency),
            description=description,
            website=website,
        )

    @property
    def industry_name(self) -> str:
        """산업군 이름"""
        return self.industry.name

    def update(self, **kwargs) -> None:
        """엔티티 업데이트"""
        for key, value in kwargs.items():
            if hasattr(self, key) and key not in ("id", "created_at"):
                setattr(self, key, value)
        self.updated_at = datetime.utcnow()

    def deactivate(self) -> None:
        """비활성화"""
        self.is_active = False
        self.updated_at = datetime.utcnow()

    def activate(self) -> None:
        """활성화"""
        self.is_active = True
        self.updated_at = datetime.utcnow()
