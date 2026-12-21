from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "CashBuddy AI"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api"
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (PostgreSQL default; SQLite supported for isolated tests/local fallback)
    DATABASE_URL: str = "sqlite:///./cashbuddy_dev.db"

    # Security
    SECRET_KEY: str = "dev-only-change-me-in-production-cashbuddy-ai-secret-key-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    OTP_EXPIRE_MINUTES: int = 5
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30

    # Email
    EMAIL_PROVIDER: str = "console"  # resend | sendgrid | console
    EMAIL_FROM: str = "no-reply@cashbuddy.ai"
    RESEND_API_KEY: str = ""
    SENDGRID_API_KEY: str = ""
    ALLOW_DEV_RESET_PREVIEW: bool = False

    # AI
    AI_PROVIDER: str = "gemini"  # gemini | openai_compatible | disabled
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    OPENAI_COMPAT_BASE_URL: str = ""
    OPENAI_COMPAT_API_KEY: str = ""
    OPENAI_COMPAT_MODEL: str = ""

    # Uploads
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        # Render/Heroku sometimes emit postgres:// or postgresql://
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return value.replace("postgres://", "postgresql+psycopg://", 1)
            if value.startswith("postgresql://") and "+psycopg" not in value:
                return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def email_configured(self) -> bool:
        if self.EMAIL_PROVIDER == "resend":
            return bool(self.RESEND_API_KEY)
        if self.EMAIL_PROVIDER == "sendgrid":
            return bool(self.SENDGRID_API_KEY)
        return False

    @property
    def ai_configured(self) -> bool:
        if self.AI_PROVIDER == "gemini":
            return bool(self.GEMINI_API_KEY)
        if self.AI_PROVIDER == "openai_compatible":
            return bool(self.OPENAI_COMPAT_BASE_URL and self.OPENAI_COMPAT_API_KEY and self.OPENAI_COMPAT_MODEL)
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
