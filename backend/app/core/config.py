"""Application settings, read from environment variables (see backend/.env.example)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://jobagent:jobagent@localhost:5432/jobagent"
    redis_url: str = "redis://localhost:6379/0"
    log_level: str = "INFO"
    timezone: str = "Africa/Kampala"

    # Crawler
    crawler_user_agent: str = (
        "JobAgentUG/0.1 (+https://github.com/KwikirizaDan/ats-docs-generator; job alert bot)"
    )
    crawl_interval_hours: int = Field(default=6, ge=1, le=24)
    crawl_request_delay_seconds: float = Field(default=2.0, ge=0.0)
    crawl_max_list_pages: int = Field(default=10, ge=1)
    crawl_timeout_seconds: float = 30.0

    # Telegram (bot features arrive in later phases; admin alerts use it now)
    telegram_bot_token: SecretStr | None = None
    telegram_webhook_secret: SecretStr | None = None
    admin_telegram_chat_id: str | None = None

    # Later phases
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    clerk_secret_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
