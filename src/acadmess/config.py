"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DEFAULT_SESSION_SECRET = "dev-insecure-change-me-in-env"


class Settings(BaseSettings):
    """Typed configuration for Acadmess."""

    model_config = SettingsConfigDict(
        env_prefix="ACADMESS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env_mode: Literal["dev", "production"] = "dev"
    org_mode: bool = False
    allow_self_scope: bool = True
    stdio_owner_mode: bool = False
    session_secret: str = _DEV_DEFAULT_SESSION_SECRET
    public_base_url: str = "http://127.0.0.1:8080"
    oauth_access_token_ttl_seconds: int = 43200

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

    # Workspace quotas & async ingestion defaults (Phases 12-16)
    default_personal_max_storage_bytes: int = 100 * 1024 * 1024
    default_personal_max_documents: int = 25
    default_personal_max_pages: int = 1000
    default_group_max_storage_bytes: int = 250 * 1024 * 1024
    default_group_max_documents: int = 100
    default_group_max_pages: int = 4000
    max_groups_per_user: int = 3
    group_invite_ttl_hours: int = 24
    default_university_max_storage_bytes: int = 10 * 1024 * 1024 * 1024
    default_university_max_documents: int = 2000
    default_university_max_pages: int = 100000
    max_upload_mb: int = 25
    ingestion_workers: int = 1
    storage_backend: Literal["local", "azure_blob"] = "local"
    azure_storage_connection_string: str | None = None
    azure_storage_container: str = "acadmess"
    azure_storage_prefix: str = ""

    @model_validator(mode="after")
    def _validate_production_security(self) -> "Settings":
        """Fail closed if insecure dev toggles are enabled in production."""
        if self.env_mode == "production":
            if self.allow_self_scope:
                raise ValueError(
                    "ACADMESS_ALLOW_SELF_SCOPE=true is forbidden when ACADMESS_ENV_MODE=production."
                )
            if self.stdio_owner_mode:
                raise ValueError(
                    "ACADMESS_STDIO_OWNER_MODE=true is forbidden when ACADMESS_ENV_MODE=production."
                )
            if (
                not self.session_secret
                or self.session_secret == _DEV_DEFAULT_SESSION_SECRET
                or len(self.session_secret) < 32
            ):
                raise ValueError(
                    "ACADMESS_SESSION_SECRET must be a strong (>=32 char) secret in production."
                )
        if self.storage_backend == "azure_blob" and not (
            self.azure_storage_connection_string or ""
        ).strip():
            raise ValueError(
                "ACADMESS_AZURE_STORAGE_CONNECTION_STRING is required "
                "when ACADMESS_STORAGE_BACKEND=azure_blob."
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
