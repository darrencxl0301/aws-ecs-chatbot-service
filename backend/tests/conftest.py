"""Test fixtures.

By default the tests run against a temporary SQLite file so they are fast and need nothing
installed. If TEST_DATABASE_URL is set (CI does this) they run against that PostgreSQL
database instead, which must already be migrated with `alembic upgrade head`.
"""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.api.config import Settings
from backend.api.db import Base
from backend.api.main import create_app


@pytest.fixture()
def settings(tmp_path) -> Settings:
    url = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/test.db"
    return Settings(
        database_url=url,
        llm_provider="mock",
        storage_backend="local",
        local_storage_dir=str(tmp_path / "uploads"),
        max_upload_bytes=1024,
    )


@pytest.fixture()
def app(settings):
    app = create_app(settings)
    engine = app.state.engine
    if os.getenv("TEST_DATABASE_URL"):
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE messages, files, sessions RESTART IDENTITY CASCADE"))
    else:
        Base.metadata.create_all(engine)
    yield app
    engine.dispose()


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client
