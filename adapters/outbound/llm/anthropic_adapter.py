from typing import List

from adapters.outbound.llm.base_llm_adapter import BaseLLMAdapter


class AnthropicAdapter(BaseLLMAdapter):
    """Anthropic Claude API 어댑터"""

    def __init__(self, api_key: str, model: str = "claude-3-sonnet-20240229"):
        super().__init__(api_key, model)
        self._client = None

    @property
    def client(self):
        """Lazy initialization of Anthropic client"""
        if self._client is None:
            try:
                import anthropic

                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError(
                    "anthropic package is not installed. Please install it with: pip install anthropic"
                )
        return self._client

    def _call_api(self, messages: List[dict], temperature: float = 0.7) -> str:
        """Anthropic API 호출"""
        # Anthropic API 형식에 맞게 변환
        system_message = ""
        user_messages = []

        for msg in messages:
            if msg["role"] == "system":
                system_message = msg["content"]
            else:
                user_messages.append(msg)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=2000,
            system=system_message,
            messages=user_messages,
            temperature=temperature,
        )
        return response.content[0].text
