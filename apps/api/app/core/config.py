"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration for the AI Sales Department API."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AI Sales Department"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:3000"

    # Security & Authentication
    AUTH_PROVIDER: str = "supabase"  # "supabase" (production/default) or "local_jwt" (dev/test only)
    JWT_SECRET_KEY: str = "dev-insecure-secret-change-before-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    AUTH_REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    AUTH_COOKIE_DOMAIN: str = ""
    CREDENTIALS_ENCRYPTION_KEY: str = "dev-insecure-credentials-key-change-in-prod"
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""

    def validate_auth_configuration(self) -> None:
        """Enforce fail-closed auth configuration (never allow local_jwt in production)."""
        provider = (self.AUTH_PROVIDER or "").strip().lower()
        env = (self.APP_ENV or "development").strip().lower()
        if provider not in {"supabase", "local_jwt"}:
            raise RuntimeError(f"Unsupported AUTH_PROVIDER '{self.AUTH_PROVIDER}'. Expected 'supabase' or 'local_jwt'.")
        if env == "production" and provider != "supabase":
            raise RuntimeError("AUTH_PROVIDER='local_jwt' is strictly forbidden when APP_ENV='production'. Configure Supabase Auth.")
        if provider == "supabase" and not (self.SUPABASE_JWT_SECRET.strip() or self.SUPABASE_URL.strip()):
            raise RuntimeError("AUTH_PROVIDER='supabase' requires SUPABASE_JWT_SECRET or SUPABASE_URL.")

    # Database
    DATABASE_URL: str = "sqlite:///./ai_sales_dept_dev.db"
    DATABASE_ADMIN_URL: str = ""

    # AI / LLM (Free-tier-first)
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"

    # External Providers (unconfigured by default)
    APOLLO_API_KEY: str = ""
    GOOGLE_PLACES_API_KEY: str = ""
    EMAIL_VERIFIER_API_KEY: str = ""
    EMAIL_PROVIDER: str = "unconfigured"
    WHATSAPP_PROVIDER: str = "unconfigured"
    SMS_PROVIDER: str = "unconfigured"
    VOICE_PROVIDER: str = "unconfigured"
    CALENDAR_PROVIDER: str = "unconfigured"

    # Safety & Budget Defaults
    DEFAULT_OPERATING_MODE: str = "draft_and_approve"
    DEFAULT_DAILY_API_BUDGET_USD: float = 5.0
    DEFAULT_MONTHLY_API_BUDGET_USD: float = 50.0
    GLOBAL_KILL_SWITCH: bool = False

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
