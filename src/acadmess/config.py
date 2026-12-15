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

    database_url: str = "postgresql+psycopg://acadmess:acadmess@localhost:5433/acadmess"
    storage_root: Path = Path("./data/storage")
    render_tmp_dir: Path = Path("./data/render_tmp")

    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_dim: int = 768
    embedding_device: str = "auto"

    reranker_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-base"

    vision_provider: Literal["noop", "gemini"] = "noop"
    gemini_api_key: str | None = None
    gemini_vision_model: str = "gemini-2.5-flash"
    vision_max_assets_per_doc: int = 50
    libreoffice_mode: Literal["docker", "local"] = "docker"
    libreoffice_service: str = "libreoffice"

    api_bearer_token: str | None = None
    protect_ui: bool = False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
