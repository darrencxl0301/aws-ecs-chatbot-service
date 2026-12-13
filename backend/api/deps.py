"""Dependencies that expose application state to the routes."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from backend.api.config import Settings
from backend.api.storage import Storage
from backend.providers import LLMProvider


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory


def _provider(request: Request) -> LLMProvider:
    return request.app.state.provider


def _storage(request: Request) -> Storage:
    return request.app.state.storage


SettingsDep = Annotated[Settings, Depends(_settings)]
SessionFactoryDep = Annotated[sessionmaker[Session], Depends(_session_factory)]
ProviderDep = Annotated[LLMProvider, Depends(_provider)]
StorageDep = Annotated[Storage, Depends(_storage)]
