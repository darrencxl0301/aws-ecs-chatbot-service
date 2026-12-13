"""Deterministic, free provider used by tests, local runs and load tests."""

from backend.providers.base import LLMResult


class MockProvider:
    name = "mock"

    def complete(self, messages: list[dict[str, str]]) -> LLMResult:
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        text = f"[mock] You said: {last_user}"
        tokens_in = sum(len(m["content"].split()) for m in messages)
        return LLMResult(text=text, tokens_in=tokens_in, tokens_out=len(text.split()))
