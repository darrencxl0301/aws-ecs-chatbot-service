"""Chat endpoints."""

import logging
import uuid

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from backend.api.deps import ProviderDep, SessionFactoryDep, SettingsDep
from backend.api.models import ChatSession, Message
from backend.api.schemas import ChatRequest, ChatResponse, MessageOut
from backend.providers import LLMError

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/chat", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    factory: SessionFactoryDep,
    provider: ProviderDep,
    settings: SettingsDep,
) -> ChatResponse:
    # Phase 1: find or create the session and read recent history.
    with factory() as db:
        if body.session_id is None:
            chat_session = ChatSession()
            db.add(chat_session)
            db.commit()
            session_id = chat_session.id
        else:
            if db.get(ChatSession, body.session_id) is None:
                raise HTTPException(status_code=404, detail="session not found")
            session_id = body.session_id
        recent = db.scalars(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(settings.history_messages)
        ).all()
        history = [{"role": m.role, "content": m.content} for m in reversed(recent)]

    # The database connection is released before the slow external call, so a slow LLM
    # cannot exhaust the connection pool.
    prompt = [*history, {"role": "user", "content": body.message}]
    try:
        result = provider.complete(prompt)
    except LLMError as exc:
        logger.warning(
            "llm call failed", extra={"provider": provider.name, "retryable": exc.retryable}
        )
        raise HTTPException(status_code=503, detail="LLM provider unavailable") from exc

    # Phase 2: store both turns.
    with factory() as db:
        db.add_all(
            [
                Message(
                    session_id=session_id,
                    role="user",
                    content=body.message,
                    tokens_in=result.tokens_in,
                ),
                Message(
                    session_id=session_id,
                    role="assistant",
                    content=result.text,
                    tokens_out=result.tokens_out,
                ),
            ]
        )
        db.commit()

    logger.info(
        "chat completed",
        extra={
            "provider": provider.name,
            "tokens_in": result.tokens_in,
            "tokens_out": result.tokens_out,
        },
    )
    return ChatResponse(
        session_id=session_id,
        reply=result.text,
        provider=provider.name,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
    )


@router.get("/sessions/{session_id}/messages", response_model=list[MessageOut])
def list_messages(
    session_id: uuid.UUID,
    factory: SessionFactoryDep,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[Message]:
    with factory() as db:
        if db.get(ChatSession, session_id) is None:
            raise HTTPException(status_code=404, detail="session not found")
        return list(
            db.scalars(
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.created_at, Message.id)
                .limit(limit)
            )
        )
