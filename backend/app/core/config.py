"""Core application configuration loaded from environment variables."""

from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed runtime configuration using environment variables with safe defaults."""

    model_config = SettingsConfigDict(
        env_prefix="NHSP_",
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_path: str = str(BACKEND_ROOT / "data" / "nhsp_assistant.db")
    playwright_profile_dir: str = str(BACKEND_ROOT / "data" / "browser_profile")
    session_state_path: str = str(BACKEND_ROOT / "data" / "storage_state.json")

    portal_base_url: str = "https://bank.nhsp.uk"
    portal_login_url: str = "https://bank.nhsp.uk/mybank/login"
    portal_headless: bool = True
    use_mock_portal: bool = False

    default_poll_interval_seconds: int = Field(default=120, ge=30, le=3600)
    min_poll_interval_seconds: int = Field(default=60, ge=30, le=3600)
    max_backoff_seconds: int = Field(default=900, ge=60, le=7200)

    # Booking policy & safety master controls:
    # Automated booking stays disabled unless explicitly permitted by portal rules
    # AND enabled by the user's master switch.
    auto_booking_allowed_by_policy: bool = False
    auto_booking_master_switch: bool = False

    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_database_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def resolved_profile_dir(self) -> Path:
        p = Path(self.playwright_profile_dir)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def resolved_session_state_path(self) -> Path:
        p = Path(self.session_state_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
