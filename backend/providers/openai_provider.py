"""OpenAI chat completions over plain HTTP, with timeout, bounded retries and backoff."""

import random
import time
from collections.abc import Callable

import httpx

from backend.providers.base import LLMError, LLMResult


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 20.0,
        max_retries: int = 2,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._model = model
        self._max_retries = max_retries
        self._sleep = sleep
        self._client = client or httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    def complete(self, messages: list[dict[str, str]]) -> LLMResult:
        attempt = 0
        while True:
            error = self._attempt(messages)
            if isinstance(error, LLMResult):
                return error
            if not error.retryable or attempt >= self._max_retries:
                raise error
            # Exponential backoff with jitter, capped.
            self._sleep(min(8.0, 0.5 * 2**attempt) * (0.5 + random.random() / 2))
            attempt += 1

    def _attempt(self, messages: list[dict[str, str]]) -> LLMResult | LLMError:
        try:
            response = self._client.post(
                "/chat/completions", json={"model": self._model, "messages": messages}
            )
        except httpx.TransportError as exc:  # includes timeouts
            return LLMError(f"request failed: {type(exc).__name__}", retryable=True)

        if response.status_code == 200:
            try:
                data = response.json()
                usage = data.get("usage", {})
                return LLMResult(
                    text=data["choices"][0]["message"]["content"],
                    tokens_in=int(usage.get("prompt_tokens", 0)),
                    tokens_out=int(usage.get("completion_tokens", 0)),
                )
            except (KeyError, IndexError, TypeError, ValueError):
                return LLMError("unexpected response shape")

        retryable = response.status_code == 429 or response.status_code >= 500
        return LLMError(f"provider returned HTTP {response.status_code}", retryable=retryable)
