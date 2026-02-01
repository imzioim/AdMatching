from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """애플리케이션 설정"""

    # Database
    database_url: str = "sqlite:///ad_matching.db"

    # LLM Configuration
    llm_provider: str = "ollama"  # "openai" or "anthropic"
    llm_model: Optional[str] = "qwen2:7b"
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    ollama_base_url: str = "http://localhost:11434"

    # Application
    app_name: str = "인플루언서 매칭 플랫폼"
    debug: bool = False

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }
