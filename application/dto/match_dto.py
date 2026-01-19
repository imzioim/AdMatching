from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from domain.entities.match_result import MatchResult
from domain.entities.influencer import Influencer
from domain.entities.campaign import Campaign


@dataclass
class MatchResultResponseDTO:
    """매칭 결과 응답 DTO"""

    id: str
    campaign_id: str
    campaign_name: str
    influencer_id: str
    influencer_name: str
    influencer_email: str
    influencer_categories: List[str]
    influencer_platforms: dict
    influencer_total_followers: int
    influencer_base_price: float

    # 점수
    category_score: float
    budget_score: float
    follower_score: float
    engagement_score: float
    platform_score: float
    total_score: float

    # LLM 분석
    llm_recommendation: str
    llm_analysis: str
    strengths: List[str]
    considerations: List[str]

    # 상태
    status: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(
        cls,
        match_result: MatchResult,
        influencer: Influencer,
        campaign: Campaign,
    ) -> "MatchResultResponseDTO":
        """엔티티에서 DTO 생성"""
        return cls(
            id=str(match_result.id),
            campaign_id=str(match_result.campaign_id),
            campaign_name=campaign.name,
            influencer_id=str(match_result.influencer_id),
            influencer_name=influencer.name,
            influencer_email=influencer.email,
            influencer_categories=influencer.category_names,
            influencer_platforms=influencer.platform_dict,
            influencer_total_followers=influencer.total_followers,
            influencer_base_price=float(influencer.base_price.amount),
            category_score=match_result.score.category_score,
            budget_score=match_result.score.budget_score,
            follower_score=match_result.score.follower_score,
            engagement_score=match_result.score.engagement_score,
            platform_score=match_result.score.platform_score,
            total_score=match_result.score.total_score,
            llm_recommendation=match_result.llm_recommendation,
            llm_analysis=match_result.llm_analysis,
            strengths=match_result.strengths,
            considerations=match_result.considerations,
            status=match_result.status.value,
            created_at=match_result.created_at,
            updated_at=match_result.updated_at,
        )

    @classmethod
    def from_entity_simple(
        cls,
        match_result: MatchResult,
        influencer_name: str = "",
        influencer_email: str = "",
        influencer_categories: Optional[List[str]] = None,
        influencer_platforms: Optional[dict] = None,
        influencer_total_followers: int = 0,
        influencer_base_price: float = 0,
        campaign_name: str = "",
    ) -> "MatchResultResponseDTO":
        """엔티티에서 간단한 DTO 생성 (연관 엔티티 정보 제공)"""
        return cls(
            id=str(match_result.id),
            campaign_id=str(match_result.campaign_id),
            campaign_name=campaign_name,
            influencer_id=str(match_result.influencer_id),
            influencer_name=influencer_name,
            influencer_email=influencer_email,
            influencer_categories=influencer_categories or [],
            influencer_platforms=influencer_platforms or {},
            influencer_total_followers=influencer_total_followers,
            influencer_base_price=influencer_base_price,
            category_score=match_result.score.category_score,
            budget_score=match_result.score.budget_score,
            follower_score=match_result.score.follower_score,
            engagement_score=match_result.score.engagement_score,
            platform_score=match_result.score.platform_score,
            total_score=match_result.score.total_score,
            llm_recommendation=match_result.llm_recommendation,
            llm_analysis=match_result.llm_analysis,
            strengths=match_result.strengths,
            considerations=match_result.considerations,
            status=match_result.status.value,
            created_at=match_result.created_at,
            updated_at=match_result.updated_at,
        )

    def to_dict(self) -> dict:
        """딕셔너리로 변환"""
        return {
            "id": self.id,
            "campaign_id": self.campaign_id,
            "campaign_name": self.campaign_name,
            "influencer_id": self.influencer_id,
            "influencer_name": self.influencer_name,
            "influencer_email": self.influencer_email,
            "influencer_categories": self.influencer_categories,
            "influencer_platforms": self.influencer_platforms,
            "influencer_total_followers": self.influencer_total_followers,
            "influencer_base_price": self.influencer_base_price,
            "category_score": self.category_score,
            "budget_score": self.budget_score,
            "follower_score": self.follower_score,
            "engagement_score": self.engagement_score,
            "platform_score": self.platform_score,
            "total_score": self.total_score,
            "llm_recommendation": self.llm_recommendation,
            "llm_analysis": self.llm_analysis,
            "strengths": self.strengths,
            "considerations": self.considerations,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
