from typing import List

from adapters.outbound.llm.base_llm_adapter import BaseLLMAdapter


class OpenAIAdapter(BaseLLMAdapter):
    """OpenAI API 어댑터"""

    def __init__(self, api_key: str, model: str = "gpt-4-turbo-preview"):
        super().__init__(api_key, model)
        self._client = None

    @property
    def client(self):
        """Lazy initialization of OpenAI client"""
        if self._client is None:
            try:
                import openai

                self._client = openai.OpenAI(api_key=self.api_key)
            except ImportError:
                raise ImportError(
                    "openai package is not installed. Please install it with: pip install openai"
                )
        return self._client

    def _call_api(self, messages: List[dict], temperature: float = 0.7) -> str:
        """OpenAI API 호출"""
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=2000,
        )
        return response.choices[0].message.content
