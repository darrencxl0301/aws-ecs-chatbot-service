"""Application settings, read from environment variables (and an optional .env file)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database: either a full URL, or separate parts. On ECS the fields of a Secrets Manager
    # secret are injected as separate variables, so the parts form is the one used in the cloud.
    database_url: str | None = None
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "chat"
    db_user: str = "chat"
    db_password: str = "chat"  # local development default only; overridden in every deployment
    db_sslmode: str | None = None
    db_pool_size: int = 5

    # LLM access
    llm_provider: str = "mock"  # "mock" or "openai"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    llm_timeout_seconds: float = 20.0
    llm_max_retries: int = 2
    history_messages: int = 10

    # File storage
    storage_backend: str = "local"  # "local" or "s3"
    local_storage_dir: str = "local-data/uploads"
    s3_bucket: str | None = None
    s3_prefix: str = "uploads/"
    max_upload_bytes: int = 5 * 1024 * 1024

    log_level: str = "INFO"

    @property
    def sqlalchemy_url(self) -> str | URL:
        if self.database_url:
            return self.database_url
        query = {"sslmode": self.db_sslmode} if self.db_sslmode else {}
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query=query,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
