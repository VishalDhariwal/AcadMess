"""Storage backends for original documents and rendered assets."""

from acadmess.storage.base import (
    StorageBackend,
    asset_image_key,
    document_source_key,
    page_image_key,
)
from acadmess.storage.local import LocalFilesystemStorage

__all__ = [
    "LocalFilesystemStorage",
    "StorageBackend",
    "asset_image_key",
    "document_source_key",
    "page_image_key",
]
