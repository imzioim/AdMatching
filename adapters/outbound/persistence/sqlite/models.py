from sqlalchemy import (
    Column,
    String,
    Float,
    Boolean,
    DateTime,
    Text,
    JSON,
    Numeric,
)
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

    def __repr__(self) -> str:
        return f"<InfluencerModel(id={self.id}, name={self.name})>"
