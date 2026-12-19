"""Application settings, loaded from environment variables (and an optional .env file)."""
import logging
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "PropertyCheck AI"
    environment: str = "development"  # development | test | production
    app_version: str = "3.0.0"  # set to the git commit at build time (see deploy/cloudbuild.yaml)
    log_format: str = "text"  # text | json (json suits Cloud Logging and most log collectors)
    log_level: str = "INFO"
    api_docs_enabled: bool = True  # /api/docs; turn off if you do not want the public API explorer
    database_url: str = "postgresql+psycopg://pc:pc@localhost:5432/propertycheck"

    jwt_secret: str = "change-me-in-production"  # outside production a weak or well-known value is replaced (see _local_jwt_secret)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 24
    cookie_name: str = "pc_session"
    cookie_secure: bool = False

    cors_origins: str = "http://localhost:3000"
    storage_dir: Path = BASE_DIR / "storage"
    # Noto fonts for PDF reports in Indian languages (Debian/Ubuntu package fonts-noto-core)
    report_font_dir: Path = Path("/usr/share/fonts/truetype/noto")
    max_upload_mb: int = 15

    # Gemini. Vertex AI is preferred (GOOGLE_CLOUD_PROJECT + ADC); an API key works for local dev.
    google_cloud_project: str | None = None
    google_cloud_location: str = "asia-south1"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    # Where Vertex AI serves Gemini. "global" has every current model; a regional location such as
    # asia-south1 keeps processing in that region where the model is offered there.
    gemini_location: str = "global"
    gemini_thinking_level: str = "low"  # minimal | low | medium | high: more thinking is slower and costs more
    gemini_timeout_seconds: int = 45
    ai_enabled: bool = True

    # Land-record connectors. "mock" serves clearly labelled synthetic data.
    # Real connectors are only used when their credentials are configured.
    default_connector: str = "mock"
    partner_api_base_url: str | None = None
    partner_api_key: str | None = None
    partner_api_states: str = ""  # comma separated state codes served by the partner API

    # Synthetic sample data. Off in production unless explicitly enabled; when off, a state with
    # no live connector returns "no live source" instead of sample records.
    sample_data_enabled: bool | None = None

    # Surepass (licensed aggregator). Endpoint paths come from the Surepass docs for the APIs on
    # your plan; the connector stays disabled until the token and land-record path are set.
    surepass_api_token: str | None = None
    surepass_base_url: str = "https://kyc-api.surepass.io/api/v1"
    surepass_land_record_path: str | None = None
    surepass_land_states: str = ""  # comma separated state codes enabled on your plan, e.g. KA,TG,GJ,MP,UK
    surepass_ecourts_path: str | None = None
    surepass_timeout_seconds: float = 45

    # Landeed Property API (official copies of land records as PDFs, paid per document found).
    # Mode: live | mock | off. Empty: live when LANDEED_API_KEY is set, mock when sample data is on.
    landeed_mode: str = ""
    landeed_api_key: str | None = None
    landeed_base_url: str = "https://api.landeed.com/api/v1/developer"
    landeed_states: str = ""  # comma separated state codes to offer; empty = every state with a mapped product
    landeed_timeout_seconds: float = 30
    landeed_wait_seconds: int = 30  # Prefer: wait=N on a new request (60 at most)
    landeed_max_amount_paise: int = 10000  # refuse a document that costs more than this (₹100)
    landeed_daily_budget_paise: int = 100000  # stop new live orders once today's charges reach this (₹1,000)
    landeed_user_daily_orders: int = 20  # per user per day
    # Paid document requests stay blocked until this is true, even with a key: they are answered
    # by the offline stand-in (documentation example data, no charge) and labelled as samples.
    landeed_allow_paid_requests: bool = False

    # Google sign-in (OAuth client ID of type "Web application"). Off when unset.
    google_oauth_client_id: str | None = None

    # Scheduled watchlist re-checks. Cloud Scheduler (or cron) calls POST /api/internal/watch/run with
    # header X-Cron-Secret, or run `python -m app.jobs.watch_runner`.
    watch_check_interval_hours: int = 24
    watch_max_properties_per_run: int = 500
    cron_secret: str | None = None

    # Who runs this site. Shown on the privacy policy, terms and contact pages. Required in production
    # by India's DPDP Act (a contact for privacy questions and grievances).
    site_operator_name: str | None = None      # legal name of the company or person running the site
    site_contact_email: str | None = None
    site_grievance_officer: str | None = None  # name of the grievance officer
    site_grievance_email: str | None = None    # defaults to site_contact_email
    site_address: str | None = None            # postal address
    site_jurisdiction: str | None = None       # city whose courts hear disputes, e.g. "Bengaluru"

    public_api_rate_per_minute: int = 120
    login_attempts_per_15min: int = 10
    # Emails that become platform admins on registration. Outside production the first user is also made admin.
    bootstrap_admin_emails: str = ""
    # Demo accounts (seeded outside production). Before sharing a demo link, set ADMIN_PASSWORD: the
    # demo admin then signs in only with it and is no longer offered on the sign-in page.
    demo_password: str = "Demo@12345"
    admin_password: str | None = None
    show_demo_logins: bool = True  # one-click demo buttons on the sign-in page
    # Gemini calls allowed per day across the site (0 = no limit). Over the limit, features use their non-AI fallback.
    ai_daily_call_limit: int = 0
    allow_private_webhook_urls: bool = False  # only for local testing of webhooks

    @property
    def sample_data(self) -> bool:
        if self.sample_data_enabled is None:
            return self.environment != "production"
        return self.sample_data_enabled

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


KNOWN_WEAK_JWT_SECRETS = {"", "change-me-in-production", "dev-only-change-me", "replace-with-64-random-chars", "changeme", "secret"}


def _local_jwt_secret(storage_dir: Path) -> str:
    """A random signing key kept in the storage folder, so sessions survive restarts. The default
    secrets are public (they are in this repository), so anyone could forge a session with them."""
    import os
    import secrets

    path = storage_dir / ".jwt_secret"
    if path.exists() and len(path.read_text().strip()) >= 32:
        return path.read_text().strip()
    tmp = storage_dir / f".jwt_secret.{os.getpid()}.{secrets.token_hex(4)}"
    tmp.write_text(secrets.token_urlsafe(48))
    os.chmod(tmp, 0o600)
    try:
        os.replace(tmp, path) if path.exists() else os.link(tmp, path)  # link: atomic, first writer wins
    except FileExistsError:
        pass
    finally:
        tmp.unlink(missing_ok=True)
    return path.read_text().strip()


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    from app.core.logging import setup_logging  # here, so even start-up warnings use LOG_FORMAT

    setup_logging(s.log_format, s.log_level)
    if s.environment == "production":
        if s.jwt_secret == "change-me-in-production" or len(s.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be set to a random value of at least 32 characters in production")
        if not s.cookie_secure:
            raise RuntimeError("COOKIE_SECURE must be true in production")
        if any("localhost" in o or "127.0.0.1" in o for o in s.cors_origin_list):
            logging.getLogger("propertycheck").warning("CORS_ORIGINS still lists localhost in production: %s", s.cors_origins)
        if not (s.site_operator_name and s.site_contact_email):
            logging.getLogger("propertycheck").warning("SITE_OPERATOR_NAME and SITE_CONTACT_EMAIL are not set: the privacy policy and contact pages show no operator details")
        if s.cron_secret and len(s.cron_secret) < 24:
            raise RuntimeError("CRON_SECRET must be at least 24 characters")
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    if s.environment != "production" and (s.jwt_secret in KNOWN_WEAK_JWT_SECRETS or len(s.jwt_secret) < 32):
        s.jwt_secret = _local_jwt_secret(s.storage_dir)
    return s
