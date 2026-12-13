"""LLM providers behind one small interface."""

from backend.api.config import Settings
from backend.providers.base import LLMError, LLMProvider, LLMResult
from backend.providers.mock import MockProvider
from backend.providers.openai_provider import OpenAIProvider

__all__ = ["LLMError", "LLMProvider", "LLMResult", "build_provider"]


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockProvider()
    if settings.llm_provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("LLM_PROVIDER=openai requires OPENAI_API_KEY")
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            base_url=settings.openai_base_url,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r}")
