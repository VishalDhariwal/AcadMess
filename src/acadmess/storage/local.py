"""Local filesystem implementation of StorageBackend."""

import os
import shutil
import tempfile
from pathlib import Path


class LocalFilesystemStorage:
    """Stores course files and rendered slide assets on the local filesystem."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def resolve_path(self, key: str) -> Path:
        """Resolve ``key`` strictly inside ``root_dir`` to prevent traversal."""
        if not key or key.startswith("/"):
            raise ValueError(f"Invalid storage key: {key!r}")
        candidate = (self.root_dir / key).resolve()
        if candidate == self.root_dir or self.root_dir not in candidate.parents:
            raise ValueError(f"Storage key escapes root directory: {key!r}")
        return candidate

    def save_bytes(self, key: str, data: bytes) -> str:
        """Atomically write ``data`` to ``key``."""
        target = self.resolve_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp_")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return key

    def save_file(self, key: str, source: Path) -> str:
        target = self.resolve_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp_")
        try:
            with source.open("rb") as input_file, os.fdopen(fd, "wb") as output_file:
                shutil.copyfileobj(input_file, output_file, length=256 * 1024)
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return key

    def copy_to_path(self, key: str, destination: Path) -> None:
        source = self.resolve_path(key)
        if not source.is_file():
            raise FileNotFoundError(f"Object not found for key: {key!r}")
        shutil.copyfile(source, destination)

    def read_bytes(self, key: str) -> bytes:
        """Read bytes from ``key``."""
        target = self.resolve_path(key)
        if not target.is_file():
            raise FileNotFoundError(f"Object not found for key: {key!r}")
        return target.read_bytes()

    def exists(self, key: str) -> bool:
        """Return True if ``key`` exists as a file."""
        return self.resolve_path(key).is_file()

    def delete(self, key: str) -> None:
        """Delete ``key`` if present."""
        target = self.resolve_path(key)
        if target.is_file():
            target.unlink()
