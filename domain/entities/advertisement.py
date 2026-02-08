"""광고/캠페인 엔티티"""

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional
from uuid import UUID, uuid4
from enum import Enum


# 광고의 상태를 4가지 중 하나로 제한하는 열거형
class AdStatus(Enum):
    DRAFT = "준비중"       # 광고 준비 단계
    ACTIVE = "진행중"      # 광고 진행 중
    COMPLETED = "완료"     # 광고 완료됨
    CANCELLED = "취소"     # 광고 취소됨


@dataclass
class Advertisement:
    """광고/캠페인 엔티티"""

    id: UUID                                    # 광고 고유 식별자
    advertiser_id: UUID                          # 이 광고를 만든 광고주의 ID
    title: str                                   # 광고 제목 (예: "갤럭시 S25 캠페인")
    concept: str                                 # 광고 컨셉 (예: "일상 속 기술")
    item: str                                    # 광고 아이템 (예: "갤럭시 S25")
    target_categories: List[str]                 # 타겟 카테고리 (예: ["Tech", "Lifestyle"])
    target_platforms: List[str]                  # 타겟 플랫폼 (예: ["Instagram", "YouTube"])
    budget: int                                  # 광고 예산 (원)
    start_date: date                             # 광고 시작일
    end_date: date                               # 광고 종료일
    description: Optional[str] = None            # 광고 상세 설명 (없을 수 있음)
    target_follower_min: int = 0                 # 최소 팔로워 수 조건
    target_follower_max: Optional[int] = None    # 최대 팔로워 수 조건 (None=제한없음)
    status: AdStatus = AdStatus.DRAFT            # 광고 상태 (기본: 준비중)
    created_at: datetime = field(default_factory=datetime.utcnow)   # 생성 일시
    updated_at: datetime = field(default_factory=datetime.utcnow)   # 수정 일시

    # id, 상태(준비중), 시각을 자동 생성하여 새 광고 객체를 만드는 팩토리 메서드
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

    # 광고 상태를 "진행중"으로 변경하고 수정 시각 갱신
    def activate(self) -> None:
        self.status = AdStatus.ACTIVE
        self.updated_at = datetime.utcnow()

    # 광고 상태를 "완료"로 변경하고 수정 시각 갱신
    def complete(self) -> None:
        self.status = AdStatus.COMPLETED
        self.updated_at = datetime.utcnow()

    # 광고 상태를 "취소"로 변경하고 수정 시각 갱신
    def cancel(self) -> None:
        self.status = AdStatus.CANCELLED
        self.updated_at = datetime.utcnow()

    # 현재 광고가 진행중인지 True/False로 반환하는 프로퍼티
    @property
    def is_active(self) -> bool:
        return self.status == AdStatus.ACTIVE
