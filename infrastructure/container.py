import os
from typing import Optional, TYPE_CHECKING

from config.settings import Settings
from llama_index.core import Settings as LlamaSettings
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.llms.ollama import Ollama as OllamaLLM
from llama_index.llms.anthropic import Anthropic as AnthropicLLM
from adapters.outbound.persistence.neo4j.database import Neo4jDatabase
from adapters.outbound.persistence.neo4j.neo4j_repository import Neo4jRepository
from adapters.outbound.persistence.neo4j.neo4j_influencer_repository import Neo4jInfluencerRepository
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from adapters.outbound.persistence.llamaindex.influencer_index import (
    InfluencerVectorIndex,
)
from adapters.outbound.persistence.llamaindex.kg_index import (
    KnowledgeGraphQueryIndex,
)
from adapters.outbound.persistence.llamaindex.match_history_index import (
    MatchHistoryIndex,
)
from adapters.outbound.persistence.llamaindex.collected_ad_index import (
    CollectedAdIndex,
)
from application.services.agent_service import AgentService

if TYPE_CHECKING:
    # 추천 포트는 타입힌트 전용(런타임은 recommendation_repository 안에서 lazy import).
    from adapters.outbound.agent.recommendation.ports.repository_port import (
        RecommendationRepositoryPort,
    )


class Container:
    """의존성 주입 컨테이너"""

    _instance: Optional["Container"] = None

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings()
        self._neo4j_database: Optional[Neo4jDatabase] = None
        self._influencer_vector_index: Optional[InfluencerVectorIndex] = None
        self._kg_query_index: Optional[KnowledgeGraphQueryIndex] = None
        self._match_history_index: Optional[MatchHistoryIndex] = None
        self._collected_ad_index: Optional[CollectedAdIndex] = None

        # LlamaIndex 글로벌 설정: LLM_PROVIDER에 따라 분기
        if self.settings.llm_provider == "openai":
            # OpenAI 어댑터는 선택적 의존성이라 사용 시점에만 import
            try:
                from llama_index.embeddings.openai import OpenAIEmbedding
                from llama_index.llms.openai import OpenAI as OpenAILLM
            except ImportError as e:
                raise ImportError(
                    "LLM_PROVIDER=openai를 사용하려면 LlamaIndex OpenAI 어댑터가 필요합니다. "
                    "다음 명령으로 설치하세요: "
                    "`uv pip install llama-index-embeddings-openai llama-index-llms-openai`"
                ) from e
            LlamaSettings.embed_model = OpenAIEmbedding(
                api_key=self.settings.openai_api_key,
            )
            LlamaSettings.llm = OpenAILLM(
                api_key=self.settings.openai_api_key,
                model=self.settings.llm_model,
            )
        elif self.settings.llm_provider == "anthropic":
            # Anthropic은 임베딩 API 없음 → 임베딩은 Ollama 유지
            LlamaSettings.embed_model = OllamaEmbedding(
                model_name=self.settings.ollama_embed_model,
                base_url=self.settings.ollama_base_url,
            )
            LlamaSettings.llm = AnthropicLLM(
                api_key=self.settings.anthropic_api_key,
                model=self.settings.llm_model,
            )
        else:  # ollama (기본값)
            LlamaSettings.embed_model = OllamaEmbedding(
                model_name=self.settings.ollama_embed_model,
                base_url=self.settings.ollama_base_url,
            )
            LlamaSettings.llm = OllamaLLM(
                model=self.settings.llm_model,
                base_url=self.settings.ollama_base_url,
                request_timeout=600.0,
            )

    @classmethod
    def get_instance(cls, settings: Optional[Settings] = None) -> "Container":
        """싱글톤 인스턴스 반환"""
        if cls._instance is None:
            cls._instance = cls(settings)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """인스턴스 리셋 (테스트용)"""
        if cls._instance and cls._instance._neo4j_database:
            cls._instance._neo4j_database.close()
        cls._instance = None

    def influencer_repository(self) -> InfluencerRepositoryPort:
        """인플루언서 리포지토리 (Neo4j)"""
        return Neo4jInfluencerRepository(self.neo4j_database)

    def recommendation_repository(self) -> "RecommendationRepositoryPort":
        """추천 파이프라인용 인플루언서 조회 포트 (RecommendationRepositoryPort).

        현재는 InMemory mock(더미 13명)으로 동작한다. Neo4j에 InfluencerProfile 필드
        (게시일·광고지표·평판 등)가 채워지면, influencer_repository()처럼 여기서
        Neo4jRecommendationRepository 분기를 추가하면 된다(호출부는 그대로).
        """
        from adapters.outbound.agent.recommendation.adapters.mocks import (
            InMemoryRecommendationRepository,
        )

        return InMemoryRecommendationRepository()

    # ===== Neo4j =====

    @property
    def neo4j_database(self) -> Neo4jDatabase:
        """Neo4j 데이터베이스 인스턴스"""
        if self._neo4j_database is None:
            self._neo4j_database = Neo4jDatabase(
                uri=self.settings.neo4j_uri,
                username=self.settings.neo4j_username,
                password=self.settings.neo4j_password,
            )
        return self._neo4j_database

    def neo4j_repository(self) -> Neo4jRepository:
        """Neo4j 리포지토리"""
        return Neo4jRepository(self.neo4j_database)

    # ===== LlamaIndex =====

    def influencer_vector_index(self) -> InfluencerVectorIndex:
        """인플루언서 벡터 인덱스 (싱글턴)"""
        if self._influencer_vector_index is None:
            self._influencer_vector_index = InfluencerVectorIndex(
                neo4j_database=self.neo4j_database,
            )
        return self._influencer_vector_index

    def kg_query_index(self) -> KnowledgeGraphQueryIndex:
        """Knowledge Graph 쿼리 인덱스 (싱글턴)"""
        if self._kg_query_index is None:
            self._kg_query_index = KnowledgeGraphQueryIndex(
                neo4j_uri=self.settings.neo4j_uri,
                neo4j_username=self.settings.neo4j_username,
                neo4j_password=self.settings.neo4j_password,
            )
        return self._kg_query_index

    def match_history_index(self) -> MatchHistoryIndex:
        """매칭 이력 벡터 인덱스 (싱글턴)"""
        if self._match_history_index is None:
            self._match_history_index = MatchHistoryIndex(
                neo4j_uri=self.settings.neo4j_uri,
                neo4j_username=self.settings.neo4j_username,
                neo4j_password=self.settings.neo4j_password,
            )
        return self._match_history_index

    def collected_ad_index(self) -> CollectedAdIndex:
        """과거 광고 데이터 벡터 인덱스 (싱글턴)"""
        if self._collected_ad_index is None:
            self._collected_ad_index = CollectedAdIndex(
                neo4j_uri=self.settings.neo4j_uri,
                neo4j_username=self.settings.neo4j_username,
                neo4j_password=self.settings.neo4j_password,
            )
        return self._collected_ad_index

    def agent_service(self, provider: Optional[str] = None) -> AgentService:
        """Agent 서비스 생성"""
        provider = provider or self.settings.llm_provider
        api_key = None
        base_url = None

        if provider == "ollama":
            base_url = self.settings.ollama_base_url
        elif provider == "openai":
            api_key = self.settings.openai_api_key
            if not api_key:
                raise ValueError(
                    "OpenAI API key가 설정되지 않았습니다. "
                    ".env 파일에 OPENAI_API_KEY를 설정해주세요."
                )
        elif provider == "anthropic":
            api_key = self.settings.anthropic_api_key
            if not api_key:
                raise ValueError(
                    "Anthropic API key가 설정되지 않았습니다. "
                    ".env 파일에 ANTHROPIC_API_KEY를 설정해주세요."
                )
        else:
            raise ValueError(f"지원하지 않는 LLM 프로바이더: {provider}")

        # Langfuse v4 CallbackHandler는 os.environ만 보므로, settings 값을 명시적으로 주입.
        # setdefault라 사용자가 직접 export한 값이 있으면 덮어쓰지 않는다.
        if self.settings.langfuse_enabled:
            os.environ.setdefault("LANGFUSE_HOST", self.settings.langfuse_host)
            if self.settings.langfuse_public_key:
                os.environ.setdefault("LANGFUSE_PUBLIC_KEY", self.settings.langfuse_public_key)
            if self.settings.langfuse_secret_key:
                os.environ.setdefault("LANGFUSE_SECRET_KEY", self.settings.langfuse_secret_key)

        return AgentService(
            influencer_repo=self.influencer_repository(),
            recommendation_repo=self.recommendation_repository(),
            provider=provider,
            api_key=api_key,
            model=self.settings.llm_model,
            base_url=base_url,
            langfuse_enabled=self.settings.langfuse_enabled,
        )
