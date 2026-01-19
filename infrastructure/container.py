from functools import lru_cache
from typing import Optional

from config.settings import Settings
from adapters.outbound.persistence.sqlite.database import Database
from adapters.outbound.persistence.sqlite.influencer_repository import (
    SQLiteInfluencerRepository,
)
from adapters.outbound.persistence.sqlite.advertiser_repository import (
    SQLiteAdvertiserRepository,
)
from adapters.outbound.persistence.sqlite.campaign_repository import (
    SQLiteCampaignRepository,
)
from adapters.outbound.persistence.sqlite.match_result_repository import (
    SQLiteMatchResultRepository,
)
from adapters.outbound.llm.llm_factory import LLMFactory, LLMProvider
from adapters.outbound.llm.base_llm_adapter import BaseLLMAdapter
from application.services.influencer_service import InfluencerService
from application.services.advertiser_service import AdvertiserService
from application.services.campaign_service import CampaignService
from application.services.matching_service import MatchingService


class Container:
    """의존성 주입 컨테이너"""

    _instance: Optional["Container"] = None

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings()
        self._database: Optional[Database] = None
        self._llm_service: Optional[BaseLLMAdapter] = None

    @classmethod
    def get_instance(cls, settings: Optional[Settings] = None) -> "Container":
        """싱글톤 인스턴스 반환"""
        if cls._instance is None:
            cls._instance = cls(settings)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """인스턴스 리셋 (테스트용)"""
        cls._instance = None

    @property
    def database(self) -> Database:
        """데이터베이스 인스턴스"""
        if self._database is None:
            self._database = Database(self.settings.database_url)
            self._database.create_tables()
        return self._database

    # Repositories
    @lru_cache
    def influencer_repository(self) -> SQLiteInfluencerRepository:
        """인플루언서 리포지토리"""
        return SQLiteInfluencerRepository(self.database)

    @lru_cache
    def advertiser_repository(self) -> SQLiteAdvertiserRepository:
        """광고주 리포지토리"""
        return SQLiteAdvertiserRepository(self.database)

    @lru_cache
    def campaign_repository(self) -> SQLiteCampaignRepository:
        """캠페인 리포지토리"""
        return SQLiteCampaignRepository(self.database)

    @lru_cache
    def match_result_repository(self) -> SQLiteMatchResultRepository:
        """매칭 결과 리포지토리"""
        return SQLiteMatchResultRepository(self.database)

    # LLM Service
    def llm_service(self) -> BaseLLMAdapter:
        """LLM 서비스"""
        if self._llm_service is None:
            provider = LLMProvider(self.settings.llm_provider)

            if provider == LLMProvider.OPENAI:
                api_key = self.settings.openai_api_key
                if not api_key:
                    raise ValueError(
                        "OpenAI API key is not configured. "
                        "Please set OPENAI_API_KEY in .env file."
                    )
            else:
                api_key = self.settings.anthropic_api_key
                if not api_key:
                    raise ValueError(
                        "Anthropic API key is not configured. "
                        "Please set ANTHROPIC_API_KEY in .env file."
                    )

            self._llm_service = LLMFactory.create(
                provider=provider,
                api_key=api_key,
                model=self.settings.llm_model,
            )
        return self._llm_service

    def set_llm_provider(self, provider: str, api_key: str, model: Optional[str] = None) -> None:
        """LLM 프로바이더 동적 변경"""
        self._llm_service = LLMFactory.from_string(
            provider_name=provider,
            api_key=api_key,
            model=model,
        )

    # Application Services
    @lru_cache
    def influencer_service(self) -> InfluencerService:
        """인플루언서 서비스"""
        return InfluencerService(self.influencer_repository())

    @lru_cache
    def advertiser_service(self) -> AdvertiserService:
        """광고주 서비스"""
        return AdvertiserService(self.advertiser_repository())

    @lru_cache
    def campaign_service(self) -> CampaignService:
        """캠페인 서비스"""
        return CampaignService(
            self.campaign_repository(),
            self.advertiser_repository(),
        )

    def matching_service(self) -> MatchingService:
        """매칭 서비스 (LLM 서비스 의존으로 매번 새로 생성)"""
        return MatchingService(
            influencer_repo=self.influencer_repository(),
            campaign_repo=self.campaign_repository(),
            match_result_repo=self.match_result_repository(),
            llm_service=self.llm_service(),
        )
