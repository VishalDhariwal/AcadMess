"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration for Acadmess."""

    model_config = SettingsConfigDict(
        env_prefix="ACADMESS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://acadmess:acadmess@localhost:5432/acadmess"
    storage_root: Path = Path("./data/storage")
    render_tmp_dir: Path = Path("./data/render_tmp")

    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_dim: int = 768

    vision_provider: Literal["noop", "gemini"] = "noop"
    libreoffice_mode: Literal["docker", "local"] = "docker"
    libreoffice_service: str = "libreoffice"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
