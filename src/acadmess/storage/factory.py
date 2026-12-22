"""Factory assembling the configured StorageBackend."""

from acadmess.config import Settings, get_settings
from acadmess.storage.base import StorageBackend
from acadmess.storage.local import LocalFilesystemStorage


def build_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Instantiate LocalFilesystemStorage from settings."""
    cfg = settings or get_settings()
    return LocalFilesystemStorage(cfg.storage_root)
