import httpx
import pytest

from backend.api.config import Settings
from backend.providers import LLMError, build_provider
from backend.providers.mock import MockProvider
from backend.providers.openai_provider import OpenAIProvider

OK_BODY = {
    "choices": [{"message": {"content": "hi!"}}],
    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
}


def make_provider(responses, max_retries=2):
    """Provider whose HTTP layer replays the given responses (or raises exceptions)."""
    calls = []
    sleeps = []

    def handler(request: httpx.Request) -> httpx.Response:
        item = responses[len(calls)]
        calls.append(request)
        if isinstance(item, Exception):
            raise item
        return item

    client = httpx.Client(
        base_url="https://example.test/v1", transport=httpx.MockTransport(handler)
    )
    provider = OpenAIProvider(
        api_key="k",
        model="m",
        max_retries=max_retries,
        client=client,
        sleep=sleeps.append,
    )
    return provider, calls, sleeps


def test_mock_provider_is_deterministic():
    result = MockProvider().complete([{"role": "user", "content": "ping"}])
    assert result.text == "[mock] You said: ping"
    assert result.tokens_in == 1


def test_success_parses_text_and_usage():
    provider, calls, _ = make_provider([httpx.Response(200, json=OK_BODY)])
    result = provider.complete([{"role": "user", "content": "hello"}])
    assert (result.text, result.tokens_in, result.tokens_out) == ("hi!", 5, 2)
    assert len(calls) == 1


def test_retries_rate_limit_then_succeeds():
    provider, calls, sleeps = make_provider(
        [httpx.Response(429), httpx.Response(503), httpx.Response(200, json=OK_BODY)]
    )
    assert provider.complete([{"role": "user", "content": "x"}]).text == "hi!"
    assert len(calls) == 3
    assert len(sleeps) == 2


def test_retries_timeouts():
    provider, calls, _ = make_provider(
        [httpx.ReadTimeout("slow"), httpx.Response(200, json=OK_BODY)]
    )
    assert provider.complete([{"role": "user", "content": "x"}]).text == "hi!"
    assert len(calls) == 2


def test_does_not_retry_client_errors():
    provider, calls, _ = make_provider([httpx.Response(400), httpx.Response(200, json=OK_BODY)])
    with pytest.raises(LLMError) as exc_info:
        provider.complete([{"role": "user", "content": "x"}])
    assert not exc_info.value.retryable
    assert len(calls) == 1


def test_gives_up_after_retry_budget():
    provider, calls, _ = make_provider([httpx.Response(500)] * 5, max_retries=2)
    with pytest.raises(LLMError):
        provider.complete([{"role": "user", "content": "x"}])
    assert len(calls) == 3  # first attempt plus two retries


def test_error_message_never_contains_response_body():
    provider, _, _ = make_provider([httpx.Response(401, text="secret-detail")], max_retries=0)
    with pytest.raises(LLMError) as exc_info:
        provider.complete([{"role": "user", "content": "x"}])
    assert "secret-detail" not in str(exc_info.value)


def test_build_provider_validates_configuration():
    assert build_provider(Settings(llm_provider="mock")).name == "mock"
    with pytest.raises(ValueError):
        build_provider(Settings(llm_provider="openai", openai_api_key=None))
    with pytest.raises(ValueError):
        build_provider(Settings(llm_provider="nope"))
    assert build_provider(Settings(llm_provider="openai", openai_api_key="k")).name == "openai"
