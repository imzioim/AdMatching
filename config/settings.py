from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """애플리케이션 설정"""

    # Database - Neo4j
    neo4j_uri: str = ""
    neo4j_username: str = ""
    neo4j_password: str = ""

    # LLM Configuration
    llm_provider: str = "ollama"  # "openai" or "anthropic"
    llm_model: Optional[str] = "qwen2.5:7b"
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_embed_model: str = "bge-m3"

    # Instagram Scraper (선택)
    instagram_username: Optional[str] = None
    instagram_password: Optional[str] = None

    # Application
    app_name: str = "인플루언서 매칭 플랫폼"
    debug: bool = False

    # Langfuse (observability — 선택)
    # 활성화하면 agent.invoke() 호출이 자동으로 Langfuse 대시보드에 trace로 기록됨.
    langfuse_enabled: bool = False
    langfuse_host: str = "http://localhost:3000"
    langfuse_public_key: Optional[str] = None
    langfuse_secret_key: Optional[str] = None

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }
