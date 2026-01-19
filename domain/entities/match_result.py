from dataclasses import dataclass, field
from datetime import datetime
from typing import List
from uuid import UUID, uuid4

from domain.enums.match_status import MatchStatus


@dataclass
class MatchScore:
    """매칭 점수 상세"""

    category_score: float  # 0-100
    budget_score: float  # 0-100
    follower_score: float  # 0-100
    engagement_score: float  # 0-100
    platform_score: float  # 0-100

    # 가중치
    CATEGORY_WEIGHT: float = 0.30
    BUDGET_WEIGHT: float = 0.20
    FOLLOWER_WEIGHT: float = 0.20
    ENGAGEMENT_WEIGHT: float = 0.15
    PLATFORM_WEIGHT: float = 0.15

    @property
    def total_score(self) -> float:
        """가중 평균 총점"""
        return (
            self.category_score * self.CATEGORY_WEIGHT
            + self.budget_score * self.BUDGET_WEIGHT
            + self.follower_score * self.FOLLOWER_WEIGHT
            + self.engagement_score * self.ENGAGEMENT_WEIGHT
            + self.platform_score * self.PLATFORM_WEIGHT
        )

    def to_dict(self) -> dict:
        """딕셔너리로 변환"""
        return {
            "category_score": self.category_score,
            "budget_score": self.budget_score,
            "follower_score": self.follower_score,
            "engagement_score": self.engagement_score,
            "platform_score": self.platform_score,
            "total_score": self.total_score,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MatchScore":
        """딕셔너리에서 생성"""
        return cls(
            category_score=data["category_score"],
            budget_score=data["budget_score"],
            follower_score=data["follower_score"],
            engagement_score=data["engagement_score"],
            platform_score=data["platform_score"],
        )


@dataclass
class MatchResult:
    """매칭 결과 엔티티"""

    id: UUID
    campaign_id: UUID
    influencer_id: UUID
    score: MatchScore
    llm_recommendation: str  # LLM이 생성한 추천 이유
    llm_analysis: str  # LLM의 상세 분석
    strengths: List[str]  # 강점 리스트
    considerations: List[str]  # 고려사항 리스트
    status: MatchStatus = MatchStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    @classmethod
    def create(
        cls,
        campaign_id: UUID,
        influencer_id: UUID,
        score: MatchScore,
        llm_recommendation: str,
        llm_analysis: str,
        strengths: List[str],
        considerations: List[str],
    ) -> "MatchResult":
        """팩토리 메서드"""
        return cls(
            id=uuid4(),
            campaign_id=campaign_id,
            influencer_id=influencer_id,
            score=score,
            llm_recommendation=llm_recommendation,
            llm_analysis=llm_analysis,
            strengths=strengths,
            considerations=considerations,
        )

    @property
    def total_score(self) -> float:
        """총점"""
        return self.score.total_score

    def accept(self) -> None:
        """매칭 수락"""
        self.status = MatchStatus.ACCEPTED
        self.updated_at = datetime.utcnow()

    def reject(self) -> None:
        """매칭 거절"""
        self.status = MatchStatus.REJECTED
        self.updated_at = datetime.utcnow()

    def complete(self) -> None:
        """매칭 완료"""
        self.status = MatchStatus.COMPLETED
        self.updated_at = datetime.utcnow()

    def cancel(self) -> None:
        """매칭 취소"""
        self.status = MatchStatus.CANCELLED
        self.updated_at = datetime.utcnow()

    @property
    def is_pending(self) -> bool:
        return self.status == MatchStatus.PENDING

    @property
    def is_accepted(self) -> bool:
        return self.status == MatchStatus.ACCEPTED

    @property
    def is_rejected(self) -> bool:
        return self.status == MatchStatus.REJECTED
