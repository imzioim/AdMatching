from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from contextlib import contextmanager
from typing import Generator

Base = declarative_base()


class Database:
    """SQLite 데이터베이스 관리 클래스"""

    def __init__(self, db_url: str = "sqlite:///ad_matching.db"):
        self.db_url = db_url
        self.engine = create_engine(
            db_url,
            echo=False,
            connect_args={"check_same_thread": False},  # SQLite 멀티스레드 지원
        )
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
        )

    def create_tables(self) -> None:
        """모든 테이블 생성"""
        # 모델 임포트하여 Base.metadata에 등록
        from adapters.outbound.persistence.sqlite.models import (
            InfluencerModel,
            AdvertiserModel,
            CampaignModel,
            MatchResultModel,
        )

        Base.metadata.create_all(self.engine)

    def drop_tables(self) -> None:
        """모든 테이블 삭제"""
        Base.metadata.drop_all(self.engine)

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """세션 컨텍스트 매니저"""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_session_instance(self) -> Session:
        """세션 인스턴스 반환 (수동 관리용)"""
        return self.SessionLocal()
