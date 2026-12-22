"""Storage backend abstractions and local filesystem implementation."""

from acadmess.storage.base import (
    StorageBackend,
    asset_image_key,
    document_source_key,
    page_image_key,
)
from acadmess.storage.factory import build_storage_backend
from acadmess.storage.local import LocalFilesystemStorage

__all__ = [
    "LocalFilesystemStorage",
    "StorageBackend",
    "asset_image_key",
    "build_storage_backend",
    "document_source_key",
    "page_image_key",
]
