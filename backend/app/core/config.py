"""Application settings, read from environment variables (see backend/.env.example)."""

from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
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

    # Private file storage (CVs, generated documents). Never served publicly.
    storage_dir: str = "./data"

    # AI agents. DeepSeek is used when its key is set, otherwise OpenAI.
    deepseek_api_key: SecretStr | None = None
    deepseek_model: str | None = None  # None: deepseek-flash
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None  # None: the Agents SDK default model
    openai_input_usd_per_million: float = 0.0  # for cost logging; set to your model's price
    openai_output_usd_per_million: float = 0.0
    openai_tracing: bool = False  # traces would copy CV text to the OpenAI dashboard
    agent_max_turns: int = 3
    max_profile_runs_per_day: int = 10  # per user: CV parses plus edits

    # Later phases
    clerk_secret_key: SecretStr | None = None

    @field_validator(
        "telegram_bot_token",
        "telegram_webhook_secret",
        "admin_telegram_chat_id",
        "deepseek_api_key",
        "deepseek_model",
        "openai_api_key",
        "openai_model",
        "clerk_secret_key",
        mode="before",
    )
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        """`KEY=` in .env means "not set", not an empty secret."""
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def ai_provider(self) -> str:
        """Who processes CVs. Shown to users when they give consent."""
        return "DeepSeek" if self.deepseek_api_key is not None else "OpenAI"

    @property
    def ai_model(self) -> str | None:
        if self.deepseek_api_key is not None:
            return self.deepseek_model or "deepseek-flash"
        return self.openai_model


@lru_cache
def get_settings() -> Settings:
    return Settings()
