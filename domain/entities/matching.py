"""인플루언서-광고 매칭 엔티티"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID, uuid4
from enum import Enum


class MatchingStatus(Enum):
    """매칭 상태"""
    PENDING = "대기중"
    ACCEPTED = "수락됨"
    REJECTED = "거절됨"
    IN_PROGRESS = "진행중"
    COMPLETED = "완료"
    CANCELLED = "취소"


@dataclass
class Matching:
    """인플루언서-광고 매칭 엔티티 (관계 데이터)"""

    id: UUID
    influencer_id: UUID
    advertisement_id: UUID
    status: MatchingStatus
    contract_amount: int
    matched_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    performance: Optional[Dict[str, Any]] = None  # {views, likes, comments, shares}
    rating: Optional[float] = None  # 1.0 ~ 5.0
    notes: Optional[str] = None

    @classmethod
    def create(
        cls,
        influencer_id: UUID,
        advertisement_id: UUID,
        contract_amount: int,
        notes: Optional[str] = None,
    ) -> "Matching":
        """팩토리 메서드"""
        return cls(
            id=uuid4(),
            influencer_id=influencer_id,
            advertisement_id=advertisement_id,
            contract_amount=contract_amount,
            status=MatchingStatus.PENDING,
            matched_at=datetime.utcnow(),
            notes=notes,
        )

    def accept(self) -> None:
        """수락"""
        self.status = MatchingStatus.ACCEPTED

    def reject(self) -> None:
        """거절"""
        self.status = MatchingStatus.REJECTED

    def start(self) -> None:
        """진행 시작"""
        self.status = MatchingStatus.IN_PROGRESS

    def complete(self, performance: Dict[str, Any], rating: float) -> None:
        """완료 처리"""
        self.status = MatchingStatus.COMPLETED
        self.completed_at = datetime.utcnow()
        self.performance = performance
        self.rating = rating

    def cancel(self) -> None:
        """취소"""
        self.status = MatchingStatus.CANCELLED

    @property
    def is_completed(self) -> bool:
        """완료 여부"""
        return self.status == MatchingStatus.COMPLETED
