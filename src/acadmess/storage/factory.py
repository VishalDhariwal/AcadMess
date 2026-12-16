"""Factory assembling the configured StorageBackend."""

from acadmess.config import Settings, get_settings
from acadmess.storage.azure_blob import AzureBlobStorage
from acadmess.storage.base import StorageBackend
from acadmess.storage.local import LocalFilesystemStorage


def build_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Instantiate LocalFilesystemStorage or AzureBlobStorage from settings."""
    cfg = settings or get_settings()
    if cfg.storage_backend == "azure_blob":
        return AzureBlobStorage(
            connection_string=cfg.azure_storage_connection_string,
            container_name=cfg.azure_storage_container,
            prefix=cfg.azure_storage_prefix,
        )
    return LocalFilesystemStorage(cfg.storage_root)
