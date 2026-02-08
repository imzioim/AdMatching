"""광고주 엔티티"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4


@dataclass
class Advertiser:
    """광고주 엔티티"""

    id: UUID                        # 고유 식별자 (UUID)
    name: str                       # 회사명 (예: 삼성전자)
    industry: str                   # 업종 (예: 전자제품, 화장품)
    contact_email: str              # 담당자 이메일
    company_size: str = "중소기업"   # 회사 규모 (대기업/중소기업/스타트업)
    total_budget: Optional[int] = None       # 총 광고 예산 (없을 수 있음)
    description: Optional[str] = None        # 회사 소개 (없을 수 있음)
    created_at: datetime = field(default_factory=datetime.utcnow)   # 생성 일시
    updated_at: datetime = field(default_factory=datetime.utcnow)   # 수정 일시
    is_active: bool = True          # 활동 중 여부

    # id, 생성일시를 자동 생성하여 새 광고주 객체를 만드는 팩토리 메서드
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

    # 원하는 속성만 골라서 업데이트하고 수정 시각을 자동 갱신
    def update(self, **kwargs) -> None:
        for key, value in kwargs.items():
            if hasattr(self, key) and value is not None:
                setattr(self, key, value)
        self.updated_at = datetime.utcnow()
