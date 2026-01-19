from enum import Enum
from typing import Optional

from adapters.outbound.llm.base_llm_adapter import BaseLLMAdapter
from adapters.outbound.llm.openai_adapter import OpenAIAdapter
from adapters.outbound.llm.anthropic_adapter import AnthropicAdapter


class LLMProvider(Enum):
    """LLM 제공자"""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class LLMFactory:
    """LLM 어댑터 팩토리"""

    DEFAULT_MODELS = {
        LLMProvider.OPENAI: "gpt-4-turbo-preview",
        LLMProvider.ANTHROPIC: "claude-3-sonnet-20240229",
    }

    @staticmethod
    def create(
        provider: LLMProvider,
        api_key: str,
        model: Optional[str] = None,
    ) -> BaseLLMAdapter:
        """LLM 어댑터 생성

        Args:
            provider: LLM 제공자 (openai 또는 anthropic)
            api_key: API 키
            model: 모델 이름 (선택적, 없으면 기본값 사용)

        Returns:
            BaseLLMAdapter: LLM 어댑터 인스턴스
        """
        if provider == LLMProvider.OPENAI:
            return OpenAIAdapter(
                api_key=api_key,
                model=model or LLMFactory.DEFAULT_MODELS[LLMProvider.OPENAI],
            )
        elif provider == LLMProvider.ANTHROPIC:
            return AnthropicAdapter(
                api_key=api_key,
                model=model or LLMFactory.DEFAULT_MODELS[LLMProvider.ANTHROPIC],
            )
        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")

    @staticmethod
    def from_string(
        provider_name: str,
        api_key: str,
        model: Optional[str] = None,
    ) -> BaseLLMAdapter:
        """문자열에서 LLM 어댑터 생성

        Args:
            provider_name: 제공자 이름 ("openai" 또는 "anthropic")
            api_key: API 키
            model: 모델 이름 (선택적)

        Returns:
            BaseLLMAdapter: LLM 어댑터 인스턴스
        """
        try:
            provider = LLMProvider(provider_name.lower())
        except ValueError:
            raise ValueError(
                f"Unknown provider: {provider_name}. "
                f"Supported providers: {[p.value for p in LLMProvider]}"
            )
        return LLMFactory.create(provider, api_key, model)
