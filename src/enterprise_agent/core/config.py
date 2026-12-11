"""Application settings.

All runtime configuration is read from environment variables (or `.env`).
Keep this module free of side effects so tests can build isolated settings.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="AGENT_",
        extra="ignore",
    )

    app_name: str = "Enterprise Agent"
    app_version: str = "0.1.0"
    environment: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: str = "INFO"

    host: str = "127.0.0.1"
    port: int = 8000

    api_keys: str = "demo-key"
    default_tenant_id: str = "demo-tenant"
    owner_api_key: str = "admin-key"

    # Explicit browser origins allowed to call the authenticated API.
    cors_origins: str = ""

    llm_provider: Literal["scripted", "openai"] = "scripted"
    llm_model: str = "gpt-4.1-mini"
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)

    checkpointer: Literal["sqlite", "memory"] = "sqlite"
    data_dir: Path = PROJECT_ROOT / "data"

    max_input_chars: int = Field(default=4000, ge=1)
    max_agent_steps: int = Field(default=6, ge=1, le=50)
    tool_timeout_seconds: float = Field(default=10.0, gt=0)
    rate_limit_per_minute: int = Field(default=60, ge=1)
    approval_roles: tuple[str, ...] = ("owner", "admin", "finance")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "checkpoints.sqlite3"

    def allowed_api_keys(self) -> set[str]:
        keys = {item.strip() for item in self.api_keys.split(",") if item.strip()}
        if self.owner_api_key.strip():
            keys.add(self.owner_api_key.strip())
        return keys

    def allowed_cors_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
