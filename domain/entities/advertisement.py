"""광고/캠페인 엔티티"""

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional
from uuid import UUID, uuid4
from enum import Enum


class AdStatus(Enum):
    """광고 상태"""
    DRAFT = "준비중"
    ACTIVE = "진행중"
    COMPLETED = "완료"
    CANCELLED = "취소"


@dataclass
class Advertisement:
    """광고/캠페인 엔티티"""

    id: UUID
    advertiser_id: UUID
    title: str
    concept: str
    item: str
    target_categories: List[str]
    target_platforms: List[str]
    budget: int
    start_date: date
    end_date: date
    description: Optional[str] = None
    target_follower_min: int = 0
    target_follower_max: Optional[int] = None
    status: AdStatus = AdStatus.DRAFT
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    @classmethod
    def create(
        cls,
        advertiser_id: UUID,
        title: str,
        concept: str,
        item: str,
        target_categories: List[str],
        target_platforms: List[str],
        budget: int,
        start_date: date,
        end_date: date,
        description: Optional[str] = None,
        target_follower_min: int = 0,
        target_follower_max: Optional[int] = None,
    ) -> "Advertisement":
        """팩토리 메서드"""
        now = datetime.utcnow()
        return cls(
            id=uuid4(),
            advertiser_id=advertiser_id,
            title=title,
            concept=concept,
            item=item,
            target_categories=target_categories,
            target_platforms=target_platforms,
            budget=budget,
            start_date=start_date,
            end_date=end_date,
            description=description,
            target_follower_min=target_follower_min,
            target_follower_max=target_follower_max,
            status=AdStatus.DRAFT,
            created_at=now,
            updated_at=now,
        )

    def activate(self) -> None:
        """광고 활성화"""
        self.status = AdStatus.ACTIVE
        self.updated_at = datetime.utcnow()

    def complete(self) -> None:
        """광고 완료"""
        self.status = AdStatus.COMPLETED
        self.updated_at = datetime.utcnow()

    def cancel(self) -> None:
        """광고 취소"""
        self.status = AdStatus.CANCELLED
        self.updated_at = datetime.utcnow()

    @property
    def is_active(self) -> bool:
        """활성 상태 여부"""
        return self.status == AdStatus.ACTIVE
