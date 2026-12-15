"""Application settings, loaded from environment variables (and an optional .env file)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "PropertyCheck AI"
    environment: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://pc:pc@localhost:5432/propertycheck"

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 24
    cookie_name: str = "pc_session"
    cookie_secure: bool = False

    cors_origins: str = "http://localhost:3000"
    storage_dir: Path = BASE_DIR / "storage"
    max_upload_mb: int = 15

    # Gemini. Vertex AI is preferred (GOOGLE_CLOUD_PROJECT + ADC); an API key works for local dev.
    google_cloud_project: str | None = None
    google_cloud_location: str = "asia-south1"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    ai_enabled: bool = True

    # Land-record connectors. "mock" serves clearly labelled synthetic data.
    # Real connectors are only used when their credentials are configured.
    default_connector: str = "mock"
    partner_api_base_url: str | None = None
    partner_api_key: str | None = None
    partner_api_states: str = ""  # comma separated state codes served by the partner API

    public_api_rate_per_minute: int = 120
    login_attempts_per_15min: int = 10
    # Emails that become platform admins on registration. Outside production the first user is also made admin.
    bootstrap_admin_emails: str = ""
    allow_private_webhook_urls: bool = False  # only for local testing of webhooks

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.environment == "production":
        if s.jwt_secret == "change-me-in-production" or len(s.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be set to a random value of at least 32 characters in production")
        if not s.cookie_secure:
            raise RuntimeError("COOKIE_SECURE must be true in production")
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    return s
