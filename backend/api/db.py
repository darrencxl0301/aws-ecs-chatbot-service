"""Database engine and session factory."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.api.config import Settings


class Base(DeclarativeBase):
    pass


def make_engine(settings: Settings) -> Engine:
    url = settings.sqlalchemy_url
    if make_url(url).get_backend_name() == "sqlite":
        # Used by the fast local test run only.
        return create_engine(url, connect_args={"check_same_thread": False})
    # Small pool and no overflow: the number of tasks times the pool size must stay below the
    # database's max_connections (see docs/architecture.md, reliability).
    return create_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=0,
        pool_pre_ping=True,
        pool_timeout=10,
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
