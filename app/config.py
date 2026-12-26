from pathlib import Path

from pydantic import Field, field_validator
from urllib.parse import urlsplit
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "app"
DEFAULT_DATABASE_URL = f"sqlite:///{(PROJECT_ROOT / 'storage/database/cyvora.db').as_posix()}"


class Settings(BaseSettings):
    app_name: str = "CYVORA"
    app_env: str = "development"
    database_url: str = ""
    allowed_hosts: str = "127.0.0.1,localhost,testserver"
    openai_api_key: str = ""
    ai_model: str = ""
    public_base_url: str = "http://127.0.0.1:8000"
    premium_price_npr: int = Field(default=999, ge=1, le=1000000)
    growth_price_npr: int = Field(default=1999, ge=1, le=1000000)
    promotion_price_npr: int = Field(default=499, ge=1, le=1000000)
    demo_subscription_days: int = Field(default=365, ge=1, le=730)
    demo_promotion_days: int = Field(default=30, ge=1, le=90)
    session_hours: int = Field(default=8, ge=1, le=24)

    @field_validator("public_base_url")
    @classmethod
    def valid_public_origin(cls, value):
        value = value.strip().rstrip("/")
        parts = urlsplit(value)
        if (len(value) > 200 or any(ord(c)<33 for c in value) or parts.scheme not in {"http","https"} or not parts.hostname
                or parts.username or parts.password or parts.path or parts.query or parts.fragment or "\\" in value):
            raise ValueError("PUBLIC_BASE_URL must be a trusted HTTP(S) origin without a path.")
        if parts.port is not None and not 1 <= parts.port <= 65535:
            raise ValueError("Invalid PUBLIC_BASE_URL port.")
        return value

    @property
    def production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def https_mode(self) -> bool:
        return self.production or self.app_env.strip().lower() == "codespaces"

    @property
    def hosts(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def session_cookie(self) -> str:
        return "__Host-cyvora_session" if self.https_mode else "cyvora_session"

    @property
    def form_cookie(self) -> str:
        return "__Host-cyvora_form" if self.https_mode else "cyvora_form"

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    @property
    def effective_database_url(self) -> str:
        return self.database_url.strip() or DEFAULT_DATABASE_URL


settings = Settings()
