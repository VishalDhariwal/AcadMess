"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DEFAULT_SESSION_SECRET = "dev-insecure-change-me-in-env"
_KNOWN_PLACEHOLDER_PARTS = (
    "change-me",
    "changeme",
    "placeholder",
    "your-secret",
    "example-secret",
    "dev-insecure",
    "replace-this",
    "password123",
    "test-secret",
    "local-secret",
    "secret-key",
)


def _is_strong_deployment_secret(value: str | None, *, min_length: int = 32) -> bool:
    # Distinct-character count is only a weak proxy for entropy. A valid random
    # 64-character hex secret can omit a few hex symbols, so don't reject it for
    # missing the full alphabet.
    if not value or len(value) < min_length or len(set(value)) < 12:
        return False
    lowered = value.lower()
    return not any(marker in lowered for marker in _KNOWN_PLACEHOLDER_PARTS)


class Settings(BaseSettings):
    """Typed configuration for Acadmess."""

    model_config = SettingsConfigDict(
        env_prefix="ACADMESS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    env_mode: Literal["dev", "production"] = "dev"
    deployment_mode: Literal["hosted", "local"] = "hosted"
    org_mode: bool = False
    dev_owner_mode: bool = False
    allow_self_scope: bool = True
    stdio_owner_mode: bool = False
    session_secret: str = Field(default=_DEV_DEFAULT_SESSION_SECRET, repr=False)
    public_base_url: str = "http://127.0.0.1:8080"
    oauth_access_token_ttl_seconds: int = 43200

    database_url: str = Field(
        default="postgresql+psycopg://acadmess:acadmess@localhost:5433/acadmess",
        repr=False,
    )
    storage_root: Path = Path("./data/storage")
    render_tmp_dir: Path = Path("./data/render_tmp")

    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_dim: int = 768
    embedding_device: str = "auto"

    reranker_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-base"

    vision_provider: Literal["noop", "gemini"] = "noop"
    gemini_api_key: str | None = Field(default=None, repr=False)
    gemini_vision_model: str = "gemini-2.5-flash"
    vision_max_assets_per_doc: int = 50
    libreoffice_mode: Literal["docker", "local"] = "docker"
    libreoffice_service: str = "libreoffice"
    ingestion_mode: Literal["inline", "external"] = "inline"

    api_bearer_token: str | None = Field(default=None, repr=False)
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
    max_upload_mb: int = Field(default=25, ge=0)
    max_request_body_mb: int = Field(default=32, ge=1)
    upload_chunk_bytes: int = Field(default=262144, ge=4096)
    max_archive_entries: int = Field(default=5000, ge=1)
    max_archive_expanded_mb: int = Field(default=512, ge=1)
    max_archive_compression_ratio: int = Field(default=200, ge=1)
    max_document_pages: int = Field(default=1000, ge=1)
    ingestion_workers: int = Field(default=1, ge=1)
    max_queued_ingestion_jobs: int = Field(default=100, ge=1)
    renderer_timeout_seconds: int = Field(default=120, ge=1)
    renderer_cpu_seconds: int = Field(default=90, ge=1)
    renderer_memory_mb: int = Field(default=2048, ge=128)
    rate_limit_window_seconds: int = Field(default=600, ge=1)
    auth_rate_limit_per_ip: int = Field(default=30, ge=1)
    auth_rate_limit_per_account: int = Field(default=8, ge=1)
    invite_rate_limit_per_ip: int = Field(default=20, ge=1)
    invite_rate_limit_per_account: int = Field(default=8, ge=1)
    discovery_rate_limit_per_ip: int = Field(default=180, ge=1)
    discovery_rate_limit_per_account: int = Field(default=90, ge=1)
    ingestion_rate_limit_per_ip: int = Field(default=30, ge=1)
    ingestion_rate_limit_per_account: int = Field(default=20, ge=1)
    trusted_proxy_ips: list[str] = Field(default_factory=list)
    storage_backend: Literal["local", "azure_blob"] = "local"
    azure_storage_connection_string: str | None = Field(default=None, repr=False)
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
            if self.dev_owner_mode:
                raise ValueError(
                    "ACADMESS_DEV_OWNER_MODE=true is forbidden when ACADMESS_ENV_MODE=production."
                )
            if not _is_strong_deployment_secret(self.session_secret):
                raise ValueError(
                    "ACADMESS_SESSION_SECRET must be strong and deployment-specific "
                    "(at least 32 characters)."
                )
            public_url = urlsplit(self.public_base_url)
            if public_url.scheme != "https" or not public_url.hostname:
                raise ValueError("ACADMESS_PUBLIC_BASE_URL must use HTTPS in production.")
            if self.api_bearer_token and not _is_strong_deployment_secret(self.api_bearer_token):
                raise ValueError(
                    "ACADMESS_API_BEARER_TOKEN must be a strong, deployment-specific "
                    "secret when set."
                )
            if self.ingestion_mode != "external":
                raise ValueError(
                    "ACADMESS_INGESTION_MODE=external is required in production so "
                    "document processing runs outside the web process."
                )
            database = urlsplit(self.database_url)
            db_password = database.password
            if (
                database.scheme not in {"postgresql", "postgresql+psycopg"}
                or not database.hostname
                or not database.username
                or not _is_strong_deployment_secret(db_password, min_length=20)
            ):
                raise ValueError(
                    "ACADMESS_DATABASE_URL must point to PostgreSQL and use a strong, "
                    "deployment-specific password in production."
                )
        elif self.dev_owner_mode:
            public_url = urlsplit(self.public_base_url)
            if public_url.hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError(
                    "ACADMESS_DEV_OWNER_MODE=true is allowed only with a loopback "
                    "ACADMESS_PUBLIC_BASE_URL."
                )
        if self.deployment_mode == "local":
            if self.storage_backend != "local":
                raise ValueError("Local deployment requires ACADMESS_STORAGE_BACKEND=local.")
            if self.vision_provider != "noop":
                raise ValueError("Local deployment requires ACADMESS_VISION_PROVIDER=noop.")
            if self.dev_owner_mode or self.stdio_owner_mode:
                raise ValueError("Local Edition does not allow development owner bypass modes.")
            if not _is_strong_deployment_secret(self.session_secret):
                raise ValueError(
                    "Local deployment requires a generated ACADMESS_SESSION_SECRET "
                    "of at least 32 characters."
                )
            database = urlsplit(self.database_url)
            if (
                database.scheme not in {"postgresql", "postgresql+psycopg"}
                or database.hostname not in {"postgres", "localhost", "127.0.0.1", "::1"}
                or not _is_strong_deployment_secret(database.password, min_length=32)
            ):
                raise ValueError(
                    "Local deployment requires a local PostgreSQL URL with a generated "
                    "database password."
                )
        if (
            self.storage_backend == "azure_blob"
            and not (self.azure_storage_connection_string or "").strip()
        ):
            raise ValueError(
                "ACADMESS_AZURE_STORAGE_CONNECTION_STRING is required "
                "when ACADMESS_STORAGE_BACKEND=azure_blob."
            )
        if self.max_request_body_mb < self.max_upload_mb:
            raise ValueError(
                "ACADMESS_MAX_REQUEST_BODY_MB must be at least ACADMESS_MAX_UPLOAD_MB."
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
