from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID, uuid4
from decimal import Decimal

from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.enums.platform_type import PlatformType


@dataclass
class Influencer:
    """인플루언서 엔티티"""

    id: UUID
    name: str
    email: str
    categories: List[Category]
    platforms: Dict[PlatformType, int]  # platform -> follower count
    base_price: Money
    description: Optional[str] = None
    engagement_rate: Optional[float] = None  # 0.0 ~ 1.0
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True

    @classmethod
    def create(
        cls,
        name: str,
        email: str,
        categories: List[str],
        platforms: Dict[str, int],
        base_price: float,
        currency: str = "KRW",
        description: Optional[str] = None,
        engagement_rate: Optional[float] = None,
    ) -> "Influencer":
        """팩토리 메서드"""
        return cls(
            id=uuid4(),
            name=name,
            email=email,
            categories=Category.from_list(categories),
            platforms={PlatformType.from_string(k): v for k, v in platforms.items()},
            base_price=Money(amount=Decimal(str(base_price)), currency=currency),
            description=description,
            engagement_rate=engagement_rate,
        )

    @property
    def total_followers(self) -> int:
        """전체 플랫폼 팔로워 합계"""
        return sum(self.platforms.values())

    @property
    def primary_platform(self) -> tuple[PlatformType, int]:
        """주력 플랫폼 (가장 팔로워가 많은)"""
        if not self.platforms:
            raise ValueError("No platforms registered")
        return max(self.platforms.items(), key=lambda x: x[1])

    @property
    def category_names(self) -> List[str]:
        """카테고리 이름 리스트"""
        return [c.name for c in self.categories]

    @property
    def platform_dict(self) -> Dict[str, int]:
        """플랫폼 딕셔너리 (문자열 키)"""
        return {p.value: f for p, f in self.platforms.items()}

    def has_category(self, category: Category) -> bool:
        """특정 카테고리를 가지고 있는지 확인"""
        return category in self.categories

    def has_category_name(self, category_name: str) -> bool:
        """특정 카테고리 이름을 가지고 있는지 확인"""
        return any(c.name.lower() == category_name.lower() for c in self.categories)

    def is_within_budget(self, budget: Money) -> bool:
        """예산 내인지 확인"""
        return self.base_price.is_within_budget(budget)

    def has_platform(self, platform: PlatformType) -> bool:
        """특정 플랫폼을 가지고 있는지 확인"""
        return platform in self.platforms

    def get_followers_for_platform(self, platform: PlatformType) -> int:
        """특정 플랫폼의 팔로워 수 반환"""
        return self.platforms.get(platform, 0)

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
