"""Application settings.

All configuration is read from environment variables (or a local ``.env`` file
during development). See ``.env.example`` for the full list. Defaults are tuned
for local development against the docker-compose Postgres/Redis services; they
must be overridden in production (Railway) — in particular ``JWT_SECRET`` and
``APP_PASSWORD_HASH``.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Database -----------------------------------------------------------
    # Matches the docker-compose Postgres service credentials.
    database_url: str = "postgresql+psycopg2://backtest:backtest@localhost:5432/backtests"

    # --- Redis / Celery (used from Phase 3) ---------------------------------
    redis_url: str = "redis://localhost:6379/0"

    # --- External APIs (not required until later phases) --------------------
    anthropic_api_key: str = ""
    databento_api_key: str = ""

    # --- Auth ---------------------------------------------------------------
    jwt_secret: str = "dev-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 720  # 30 days
    app_username: str = "harsh"
    # bcrypt hash of the single user's password. Generate one with:
    #   python backend/scripts/hash_password.py
    app_password_hash: str = ""

    # --- Data cache (used from Phase 2) -------------------------------------
    data_cache_dir: str = "./data/cache"

    # --- CORS ---------------------------------------------------------------
    # Comma-separated list of allowed origins for the frontend.
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:3000,http://127.0.0.1:3000"
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read env once per process)."""
    return Settings()
