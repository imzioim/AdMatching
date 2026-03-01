from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """애플리케이션 설정"""

    # Database - Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: str = "password123"

    # LLM Configuration
    llm_provider: str = "ollama"  # "openai", "anthropic", or "ollama"
    llm_model: Optional[str] = "GPT-OSS-20B"
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_embed_model: str = "nomic-embed-text"

    # Instagram Scraper (선택)
    instagram_username: Optional[str] = None
    instagram_password: Optional[str] = None

    # Application
    app_name: str = "인플루언서 매칭 플랫폼"
    debug: bool = False

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }
