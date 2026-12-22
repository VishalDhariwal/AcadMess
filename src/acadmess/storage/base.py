"""Abstract storage protocol and deterministic academic key helpers."""

from pathlib import Path
from typing import Protocol


class StorageBackend(Protocol):
    """Interface for storing original documents and rendered visual assets."""

    def save_bytes(self, key: str, data: bytes) -> str:
        """Persist raw bytes under ``key`` and return the stored key."""
        ...

    def save_file(self, key: str, source: Path) -> str:
        """Persist a local file by streaming it, without materializing it in memory."""
        ...

    def copy_to_path(self, key: str, destination: Path) -> None:
        """Download/copy an object to a local path using bounded memory."""
        ...

    def read_bytes(self, key: str) -> bytes:
        """Read and return raw bytes stored at ``key``."""
        ...

    def exists(self, key: str) -> bool:
        """Return True if an object exists at ``key``."""
        ...

    def delete(self, key: str) -> None:
        """Remove object at ``key`` if it exists."""
        ...

    def resolve_path(self, key: str) -> Path:
        """Return a local filesystem path for ``key`` when supported."""
        ...


def _subject_prefix(subject_id: str, workspace_id: str | None = None) -> str:
    if workspace_id:
        return f"workspaces/{workspace_id}/subjects/{subject_id}"
    return f"subjects/{subject_id}"


def document_source_key(
    subject_id: str,
    document_id: str,
    filename: str,
    *,
    workspace_id: str | None = None,
) -> str:
    """Build deterministic key for an uploaded source file."""
    # Client filenames are metadata only; storage keys use a generated stable name.
    suffix = Path(filename).suffix.lower()
    safe_name = f"source{suffix}"
    return f"{_subject_prefix(subject_id, workspace_id)}/docs/{document_id}/source/{safe_name}"


def page_image_key(
    subject_id: str,
    document_id: str,
    page_number: int,
    ext: str = "webp",
    *,
    workspace_id: str | None = None,
) -> str:
    """Build deterministic key for a rendered slide or PDF page image."""
    clean_ext = ext.lstrip(".")
    return (
        f"{_subject_prefix(subject_id, workspace_id)}/docs/{document_id}/"
        f"pages/page_{page_number:04d}.{clean_ext}"
    )


def asset_image_key(
    subject_id: str,
    document_id: str,
    page_number: int,
    asset_index: int,
    ext: str = "png",
    *,
    workspace_id: str | None = None,
) -> str:
    """Build deterministic key for a cropped diagram, chart, or equation asset."""
    clean_ext = ext.lstrip(".")
    return (
        f"{_subject_prefix(subject_id, workspace_id)}/docs/{document_id}/assets/"
        f"page_{page_number:04d}_asset_{asset_index:03d}.{clean_ext}"
    )


def _quick_prefix(document_id: str, workspace_id: str | None = None) -> str:
    if workspace_id:
        return f"workspaces/{workspace_id}/quick/{document_id}"
    return f"quick/{document_id}"


def quick_document_source_key(
    document_id: str,
    filename: str,
    *,
    workspace_id: str | None = None,
) -> str:
    """Build deterministic key for a Quick Upload source file."""
    suffix = Path(filename).suffix.lower()
    return f"{_quick_prefix(document_id, workspace_id)}/source/source{suffix}"


def quick_page_image_key(
    document_id: str,
    page_number: int,
    ext: str = "webp",
    *,
    workspace_id: str | None = None,
) -> str:
    """Build deterministic key for a Quick Upload rendered page or image."""
    clean_ext = ext.lstrip(".")
    return f"{_quick_prefix(document_id, workspace_id)}/pages/page_{page_number:04d}.{clean_ext}"


def quick_asset_image_key(
    document_id: str,
    page_number: int,
    asset_index: int,
    ext: str = "png",
    *,
    workspace_id: str | None = None,
) -> str:
    """Build deterministic key for a Quick Upload extracted visual asset."""
    clean_ext = ext.lstrip(".")
    return (
        f"{_quick_prefix(document_id, workspace_id)}/assets/"
        f"page_{page_number:04d}_asset_{asset_index:03d}.{clean_ext}"
    )
