from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    JSON,
    Numeric,
)
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from adapters.outbound.persistence.sqlite.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class InfluencerModel(Base):
    """인플루언서 SQLAlchemy 모델"""

    __tablename__ = "influencers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    categories = Column(JSON, nullable=False)  # List[str]
    platforms = Column(JSON, nullable=False)  # Dict[str, int]
    base_price_amount = Column(Numeric(15, 2), nullable=False)
    base_price_currency = Column(String(3), default="KRW")
    description = Column(Text, nullable=True)
    engagement_rate = Column(Float, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    match_results = relationship(
        "MatchResultModel", back_populates="influencer", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<InfluencerModel(id={self.id}, name={self.name})>"


class AdvertiserModel(Base):
    """광고주 SQLAlchemy 모델"""

    __tablename__ = "advertisers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    company_name = Column(String(255), nullable=False)
    contact_name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    industry = Column(String(100), nullable=False)
    total_budget_amount = Column(Numeric(15, 2), nullable=False)
    total_budget_currency = Column(String(3), default="KRW")
    description = Column(Text, nullable=True)
    website = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaigns = relationship(
        "CampaignModel", back_populates="advertiser", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<AdvertiserModel(id={self.id}, company_name={self.company_name})>"


class CampaignModel(Base):
    """캠페인 SQLAlchemy 모델"""

    __tablename__ = "campaigns"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    advertiser_id = Column(
        String(36), ForeignKey("advertisers.id"), nullable=False, index=True
    )
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    target_categories = Column(JSON, nullable=False)  # List[str]
    target_platforms = Column(JSON, nullable=False)  # List[str]
    budget_per_influencer_amount = Column(Numeric(15, 2), nullable=False)
    budget_per_influencer_currency = Column(String(3), default="KRW")
    total_budget_amount = Column(Numeric(15, 2), nullable=False)
    total_budget_currency = Column(String(3), default="KRW")
    min_followers = Column(Integer, nullable=False)
    max_followers = Column(Integer, nullable=True)
    min_engagement_rate = Column(Float, nullable=True)
    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    max_influencers = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    advertiser = relationship("AdvertiserModel", back_populates="campaigns")
    match_results = relationship(
        "MatchResultModel", back_populates="campaign", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<CampaignModel(id={self.id}, name={self.name})>"


class MatchResultModel(Base):
    """매칭 결과 SQLAlchemy 모델"""

    __tablename__ = "match_results"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    campaign_id = Column(
        String(36), ForeignKey("campaigns.id"), nullable=False, index=True
    )
    influencer_id = Column(
        String(36), ForeignKey("influencers.id"), nullable=False, index=True
    )

    # Score breakdown
    category_score = Column(Float, nullable=False)
    budget_score = Column(Float, nullable=False)
    follower_score = Column(Float, nullable=False)
    engagement_score = Column(Float, nullable=False)
    platform_score = Column(Float, nullable=False)
    total_score = Column(Float, nullable=False)

    # LLM generated content
    llm_recommendation = Column(Text, nullable=False)
    llm_analysis = Column(Text, nullable=False)
    strengths = Column(JSON, nullable=False)  # List[str]
    considerations = Column(JSON, nullable=False)  # List[str]

    status = Column(String(20), default="pending", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaign = relationship("CampaignModel", back_populates="match_results")
    influencer = relationship("InfluencerModel", back_populates="match_results")

    def __repr__(self) -> str:
        return f"<MatchResultModel(id={self.id}, campaign_id={self.campaign_id}, influencer_id={self.influencer_id})>"
