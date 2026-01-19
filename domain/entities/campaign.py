from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional, TYPE_CHECKING
from uuid import UUID, uuid4
from decimal import Decimal

from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.value_objects.follower_range import FollowerRange
from domain.enums.platform_type import PlatformType

if TYPE_CHECKING:
    from domain.entities.influencer import Influencer


@dataclass
class Campaign:
    """캠페인 엔티티"""

    id: UUID
    advertiser_id: UUID
    name: str
    description: str
    target_categories: List[Category]
    target_platforms: List[PlatformType]
    budget_per_influencer: Money
    total_budget: Money
    target_follower_range: FollowerRange
    min_engagement_rate: Optional[float] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    max_influencers: int = 10
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True

    @classmethod
    def create(
        cls,
        advertiser_id: UUID,
        name: str,
        description: str,
        target_categories: List[str],
        target_platforms: List[str],
        budget_per_influencer: float,
        total_budget: float,
        min_followers: int,
        max_followers: Optional[int] = None,
        currency: str = "KRW",
        min_engagement_rate: Optional[float] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        max_influencers: int = 10,
    ) -> "Campaign":
        """팩토리 메서드"""
        return cls(
            id=uuid4(),
            advertiser_id=advertiser_id,
            name=name,
            description=description,
            target_categories=Category.from_list(target_categories),
            target_platforms=[PlatformType.from_string(p) for p in target_platforms],
            budget_per_influencer=Money(
                amount=Decimal(str(budget_per_influencer)), currency=currency
            ),
            total_budget=Money(amount=Decimal(str(total_budget)), currency=currency),
            target_follower_range=FollowerRange(
                min_followers=min_followers, max_followers=max_followers
            ),
            min_engagement_rate=min_engagement_rate,
            start_date=start_date,
            end_date=end_date,
            max_influencers=max_influencers,
        )

    @property
    def category_names(self) -> List[str]:
        """타겟 카테고리 이름 리스트"""
        return [c.name for c in self.target_categories]

    @property
    def platform_names(self) -> List[str]:
        """타겟 플랫폼 이름 리스트"""
        return [p.value for p in self.target_platforms]

    def is_influencer_eligible(self, influencer: "Influencer") -> bool:
        """인플루언서가 캠페인 기본 조건을 충족하는지 확인"""
        # 활성 상태 체크
        if not influencer.is_active:
            return False

        # 예산 체크
        if not influencer.is_within_budget(self.budget_per_influencer):
            return False

        # 팔로워 수 체크
        if not self.target_follower_range.contains(influencer.total_followers):
            return False

        # 플랫폼 체크
        influencer_platforms = set(influencer.platforms.keys())
        target_platforms = set(self.target_platforms)
        if not influencer_platforms.intersection(target_platforms):
            return False

        # 참여율 체크
        if self.min_engagement_rate and influencer.engagement_rate:
            if influencer.engagement_rate < self.min_engagement_rate:
                return False

        return True

    def has_category_overlap(self, influencer: "Influencer") -> bool:
        """인플루언서와 카테고리 겹침이 있는지 확인"""
        campaign_categories = set(c.name.lower() for c in self.target_categories)
        influencer_categories = set(c.name.lower() for c in influencer.categories)
        return bool(campaign_categories.intersection(influencer_categories))

    def update(self, **kwargs) -> None:
        """엔티티 업데이트"""
        for key, value in kwargs.items():
            if hasattr(self, key) and key not in ("id", "advertiser_id", "created_at"):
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
