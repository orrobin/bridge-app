import logging
import secrets
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "bridge-backend"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://bridge:bridge@localhost:5432/bridge"
    redis_url: str = "redis://localhost:6379/0"

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, value: str) -> str:
        # Hosts (Render, Supabase, Heroku) hand out "postgres://" or "postgresql://"
        # URLs; SQLAlchemy would then look for psycopg2, which isn't installed.
        value = value.strip()
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    jwt_secret: str = "dev-secret-change-me"
    # Comma-separated (not JSON) so it's easy to set from a hosting provider's env var UI.
    cors_allowed_origins_raw: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_allowed_origins(self) -> list[str]:
        origins = self.cors_allowed_origins_raw.split(",")
        return [origin.strip() for origin in origins if origin.strip()]

    anthropic_api_key: str = ""
    openai_api_key: str = ""
    # Tiered per SAD Phase 8.1: cheap/fast model for safety classification and
    # routing, frontier model for the user-facing empathy/strategy reasoning.
    safety_model: str = "claude-haiku-4-5-20251001"
    generation_model: str = "claude-sonnet-5"
    embedding_model: str = "text-embedding-3-small"
    # Off by default: the heuristic providers need no API credits. Flip once
    # Anthropic API credits are available (TASKS.md T6.1/T7).
    use_llm_safety_classifier: bool = False
    use_llm_agents: bool = False
    # In-memory per-client rate limits on login/signup/analyze. Fine for a single
    # instance; move to Redis before running several instances.
    rate_limit_enabled: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


DEFAULT_JWT_SECRET = "dev-secret-change-me"


def validate_settings(settings: "Settings") -> None:
    """Never run production with a guessable JWT secret.

    Rather than crash the deploy, a missing or weak secret is replaced with a random
    per-process one: the app stays secure and up, and the log says what to fix. The
    cost is that sign-ins don't survive a restart until JWT_SECRET is set.
    """
    if not settings.is_production:
        return
    if settings.jwt_secret == DEFAULT_JWT_SECRET or len(settings.jwt_secret) < 32:
        logger.error(
            "JWT_SECRET is missing or shorter than 32 characters. Using a random secret "
            "for this process; users will be signed out on every restart until "
            "JWT_SECRET is set to a random value of 32+ characters."
        )
        settings.jwt_secret = secrets.token_urlsafe(48)


@lru_cache
def get_settings() -> Settings:
    return Settings()
