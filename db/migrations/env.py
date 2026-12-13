"""Alembic environment. The database URL comes from the same settings as the application."""

import logging.config

from alembic import context
from sqlalchemy import create_engine, pool

import backend.api.models  # noqa: F401  (registers the tables on the metadata)
from backend.api.config import get_settings
from backend.api.db import Base

config = context.config
if config.config_file_name is not None:
    logging.config.fileConfig(config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported; run against a database.")

engine = create_engine(get_settings().sqlalchemy_url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
