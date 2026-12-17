"""Azure Blob Storage implementation of StorageBackend."""

from pathlib import Path, PurePosixPath
from typing import Any


def _validate_blob_key(key: str) -> str:
    if not key or key.startswith("/") or "\\" in key:
        raise ValueError(f"Invalid storage key: {key!r}")
    parts = PurePosixPath(key).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Storage key contains unsafe path segments: {key!r}")
    return "/".join(parts)


class AzureBlobStorage:
    """Stores course files and rendered slide assets in an Azure Blob container."""

    def __init__(
        self,
        *,
        connection_string: str | None = None,
        container_name: str = "acadmess",
        prefix: str = "",
        container_client: Any | None = None,
    ) -> None:
        self.container_name = container_name
        self.prefix = prefix.strip("/")
        if container_client is not None:
            self._container = container_client
        else:
            if not connection_string or not connection_string.strip():
                raise ValueError(
                    "connection_string is required when container_client is not provided."
                )
            try:
                from azure.storage.blob import BlobServiceClient
            except ImportError as exc:
                raise RuntimeError(
                    "azure-storage-blob is required for ACADMESS_STORAGE_BACKEND=azure_blob. "
                    "Install with: uv add azure-storage-blob"
                ) from exc
            service = BlobServiceClient.from_connection_string(connection_string.strip())
            self._container = service.get_container_client(container_name)
            try:
                if not self._container.exists():
                    self._container.create_container()
            except Exception:
                # Container may already exist or caller may have container-scoped SAS permissions.
                pass

    def _blob_name(self, key: str) -> str:
        clean = _validate_blob_key(key)
        return f"{self.prefix}/{clean}" if self.prefix else clean

    def resolve_path(self, key: str) -> Path:
        _validate_blob_key(key)
        raise NotImplementedError("AzureBlobStorage objects do not have a local filesystem path.")

    def save_bytes(self, key: str, data: bytes) -> str:
        blob = self._container.get_blob_client(self._blob_name(key))
        blob.upload_blob(data, overwrite=True)
        return key

    def save_file(self, key: str, source: Path) -> str:
        blob = self._container.get_blob_client(self._blob_name(key))
        with source.open("rb") as stream:
            blob.upload_blob(stream, overwrite=True)
        return key

    def copy_to_path(self, key: str, destination: Path) -> None:
        blob = self._container.get_blob_client(self._blob_name(key))
        with destination.open("wb") as stream:
            blob.download_blob().readinto(stream)

    def read_bytes(self, key: str) -> bytes:
        blob = self._container.get_blob_client(self._blob_name(key))
        try:
            if hasattr(blob, "exists") and not blob.exists():
                raise FileNotFoundError(f"Object not found for key: {key!r}")
            downloader = blob.download_blob()
            return downloader.readall()
        except FileNotFoundError:
            raise
        except Exception as exc:
            if "ResourceNotFound" in type(exc).__name__ or "BlobNotFound" in str(exc):
                raise FileNotFoundError(f"Object not found for key: {key!r}") from exc
            raise

    def exists(self, key: str) -> bool:
        blob = self._container.get_blob_client(self._blob_name(key))
        return bool(blob.exists())

    def delete(self, key: str) -> None:
        blob = self._container.get_blob_client(self._blob_name(key))
        try:
            if not hasattr(blob, "exists") or blob.exists():
                blob.delete_blob()
        except Exception as exc:
            if "ResourceNotFound" in type(exc).__name__ or "BlobNotFound" in str(exc):
                return
            raise
