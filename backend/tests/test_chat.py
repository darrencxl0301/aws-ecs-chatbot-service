import uuid

from sqlalchemy import func, select

from backend.api.models import Message
from backend.providers import LLMError, LLMResult


class RecordingProvider:
    name = "recording"

    def __init__(self):
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages):
        self.calls.append(messages)
        return LLMResult(text=f"reply {len(self.calls)}", tokens_in=7, tokens_out=3)


class FailingProvider:
    name = "failing"

    def complete(self, messages):
        raise LLMError("boom", retryable=True)


def test_chat_creates_session_and_stores_both_turns(client):
    response = client.post("/chat", json={"message": "hello there"})
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "[mock] You said: hello there"
    assert body["provider"] == "mock"

    messages = client.get(f"/sessions/{body['session_id']}/messages").json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "hello there"
    assert messages[0]["tokens_in"] == body["tokens_in"]
    assert messages[1]["tokens_out"] == body["tokens_out"]


def test_followup_sends_history_to_provider(client, app):
    provider = RecordingProvider()
    app.state.provider = provider

    first = client.post("/chat", json={"message": "first"}).json()
    client.post("/chat", json={"session_id": first["session_id"], "message": "second"})

    assert provider.calls[0] == [{"role": "user", "content": "first"}]
    assert provider.calls[1] == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "reply 1"},
        {"role": "user", "content": "second"},
    ]


def test_history_is_limited(client, app):
    provider = RecordingProvider()
    app.state.provider = provider
    app.state.settings.history_messages = 2

    first = client.post("/chat", json={"message": "m1"}).json()
    for text in ("m2", "m3"):
        client.post("/chat", json={"session_id": first["session_id"], "message": text})

    # Third call: only the 2 most recent stored messages plus the new user message.
    assert len(provider.calls[2]) == 3
    assert provider.calls[2][-1] == {"role": "user", "content": "m3"}


def test_unknown_session_is_404(client):
    response = client.post("/chat", json={"session_id": str(uuid.uuid4()), "message": "hi"})
    assert response.status_code == 404
    assert client.get(f"/sessions/{uuid.uuid4()}/messages").status_code == 404


def test_empty_message_is_rejected(client):
    assert client.post("/chat", json={"message": ""}).status_code == 422


def test_provider_failure_returns_503_and_stores_no_messages(client, app):
    app.state.provider = FailingProvider()
    response = client.post("/chat", json={"message": "hi"})
    assert response.status_code == 503
    assert response.json() == {"detail": "LLM provider unavailable"}
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Message)) == 0
