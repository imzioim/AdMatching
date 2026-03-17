"""인플루언서-광고 매칭 엔티티"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID, uuid4
from enum import Enum


# 매칭 상태를 6가지 중 하나로 제한하는 열거형
class MatchingStatus(Enum):
    """매칭 상태"""
    PENDING = "대기중"        # 매칭 제안 후 응답 대기
    ACCEPTED = "수락됨"       # 인플루언서가 수락
    REJECTED = "거절됨"       # 인플루언서가 거절
    IN_PROGRESS = "진행중"    # 광고 진행 중
    COMPLETED = "완료"        # 광고 완료됨
    CANCELLED = "취소"        # 중간에 취소됨


# 인플루언서와 광고 사이의 매칭 관계를 표현하는 엔티티
@dataclass
class Matching:
    """인플루언서-광고 매칭 엔티티 (관계 데이터)"""

    id: UUID                                                    # 매칭 고유 식별자
    influencer_id: UUID                                         # 매칭된 인플루언서의 ID
    advertisement_id: UUID                                      # 매칭된 광고의 ID
    status: MatchingStatus                                      # 매칭 상태 (대기중/수락됨/거절됨/진행중/완료/취소)
    contract_amount: int                                        # 계약 금액 (원)
    matched_at: datetime = field(default_factory=datetime.utcnow)  # 매칭 생성 일시
    completed_at: Optional[datetime] = None                     # 광고 완료 일시 (완료 전에는 None)
    performance: Optional[Dict[str, Any]] = None                # 광고 성과 데이터 (조회수, 좋아요, 댓글, 공유)
    rating: Optional[float] = None                              # 광고주 평가 점수 (1.0~5.0)
    notes: Optional[str] = None                                 # 메모/비고

    # id, 상태(대기중), 매칭시각을 자동 생성하여 새 매칭 객체를 만드는 팩토리 메서드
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

    # 매칭 상태를 "수락됨"으로 변경
    def accept(self) -> None:
        """수락"""
        self.status = MatchingStatus.ACCEPTED

    # 매칭 상태를 "거절됨"으로 변경
    def reject(self) -> None:
        """거절"""
        self.status = MatchingStatus.REJECTED

    # 매칭 상태를 "진행중"으로 변경
    def start(self) -> None:
        """진행 시작"""
        self.status = MatchingStatus.IN_PROGRESS

    # 매칭 상태를 "완료"로 변경하고, 완료시각/성과/평점을 저장
    def complete(self, performance: Dict[str, Any], rating: float) -> None:
        """완료 처리"""
        self.status = MatchingStatus.COMPLETED
        self.completed_at = datetime.utcnow()
        self.performance = performance
        self.rating = rating

    # 매칭 상태를 "취소"로 변경
    def cancel(self) -> None:
        """취소"""
        self.status = MatchingStatus.CANCELLED

    # 현재 매칭이 완료 상태인지 True/False로 반환하는 프로퍼티
    @property
    def is_completed(self) -> bool:
        """완료 여부"""
        return self.status == MatchingStatus.COMPLETED
