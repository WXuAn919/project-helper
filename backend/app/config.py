from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    deepseek_api_key: Optional[str] = Field(default=None, alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(default="https://api.deepseek.com", alias="DEEPSEEK_BASE_URL")
    deepseek_model: str = Field(default="deepseek-v4-pro", alias="DEEPSEEK_MODEL")
    storage_dir: Path = Field(default=Path("storage"), alias="STORAGE_DIR")
    allow_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="ALLOW_ORIGINS",
    )

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.allow_origins.split(",") if origin.strip()]

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "project_helper.db"

    @property
    def repos_dir(self) -> Path:
        return self.storage_dir / "repos"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.storage_dir.is_absolute():
        settings.storage_dir = (BACKEND_DIR / settings.storage_dir).resolve()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    settings.repos_dir.mkdir(parents=True, exist_ok=True)
    return settings
