from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_JWT_SECRET = "change-me-in-.env"


class Settings(BaseSettings):
    """All settings come from environment variables prefixed CARPULA_ (or backend/.env)."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="CARPULA_", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/carpula"

    @field_validator("database_url")
    @classmethod
    def use_psycopg3(cls, url: str) -> str:
        """Hosts such as Render hand out postgres:// or postgresql:// URLs; we ship the psycopg 3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    # "production" on the hosted backend (render.yaml); anything else is development or tests.
    env: str = "development"

    # Login tokens (API gateway).
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_minutes: int = 60 * 24 * 7
    aui_email_domain: str = "aui.ma"

    # The Next.js app.
    cors_origins: list[str] = ["http://localhost:3000"]

    # Times without an offset are read in this zone.
    timezone: str = "Africa/Casablanca"

    # Shown to riders next to the seat price. No payment is taken.
    platform_fee: float = 4.0

    # Agents (LLM). They explain the fair price, judge the driver's price and propose fuel
    # prices; every number comes from code or an admin.
    # Credentials come from ANTHROPIC_API_KEY (or an `ant auth login` profile).
    ai_enabled: bool = True
    ai_model: str = "claude-opus-5-5"
    # "claude" (default) or "gemini". Gemini reads its key from GEMINI_API_KEY (free tier works).
    ai_provider: str = "claude"
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_web_tools: str = "url_context"  # add google_search on a paid key; free keys get 429
    ai_timeout_seconds: float = 5.0
    ai_max_retries: int = 2

    # Fuel price agent: web search for Morocco's pump prices, proposed for admin approval.
    fuel_watch_enabled: bool = False  # runs the daily check inside the backend (APScheduler)
    fuel_watch_hour: int = 6  # local time (timezone below)
    fuel_ai_timeout_seconds: float = 120.0
    fuel_ai_max_retries: int = 1

    # Run event handlers inside publish() instead of a worker thread (used by tests).
    events_inline: bool = False


class InsecureSettings(RuntimeError):
    pass


def check_production(s: Settings) -> None:
    """Refuse to run in production with the default login-token secret: anyone could forge logins.
    Development and tests may use it."""
    if s.env.strip().lower() == "production" and s.jwt_secret.strip() in ("", DEFAULT_JWT_SECRET):
        raise InsecureSettings(
            "CARPULA_JWT_SECRET is still the default. Set it to a long random string "
            "(32+ characters) before running with CARPULA_ENV=production."
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
