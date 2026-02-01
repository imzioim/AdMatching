"""광고주 엔티티"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4


@dataclass
class Advertiser:
    """광고주 엔티티"""

    id: UUID
    name: str
    industry: str
    contact_email: str
    company_size: str = "중소기업"  # 대기업/중소기업/스타트업
    total_budget: Optional[int] = None
    description: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True

    @classmethod
    def create(
        cls,
        name: str,
        industry: str,
        contact_email: str,
        company_size: str = "중소기업",
        total_budget: Optional[int] = None,
        description: Optional[str] = None,
    ) -> "Advertiser":
        """팩토리 메서드"""
        now = datetime.utcnow()
        return cls(
            id=uuid4(),
            name=name,
            industry=industry,
            contact_email=contact_email,
            company_size=company_size,
            total_budget=total_budget,
            description=description,
            created_at=now,
            updated_at=now,
        )

    def update(self, **kwargs) -> None:
        """엔티티 업데이트"""
        for key, value in kwargs.items():
            if hasattr(self, key) and value is not None:
                setattr(self, key, value)
        self.updated_at = datetime.utcnow()
