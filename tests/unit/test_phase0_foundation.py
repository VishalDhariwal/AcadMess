"""Unit tests for Phase 0 foundation components."""

from pathlib import Path

import pytest

from acadmess.config import Settings
from acadmess.db import Base
from acadmess.providers import NoOpVisionProvider
from acadmess.storage import (
    LocalFilesystemStorage,
    asset_image_key,
    document_source_key,
    page_image_key,
)


def test_settings_defaults() -> None:
    cfg = Settings()
    assert cfg.embedding_model == "BAAI/bge-base-en-v1.5"
    assert cfg.embedding_dim == 768
    assert cfg.vision_provider == "noop"
    assert cfg.libreoffice_mode == "docker"


def test_local_storage_roundtrip_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalFilesystemStorage(tmp_path)
    key = page_image_key("nlp", "doc1", 3)
    assert key == "subjects/nlp/docs/doc1/pages/page_0003.webp"

    storage.save_bytes(key, b"slide-bytes")
    assert storage.exists(key)
    assert storage.read_bytes(key) == b"slide-bytes"

    storage.delete(key)
    assert not storage.exists(key)

    with pytest.raises(ValueError):
        storage.resolve_path("../escape.txt")
    with pytest.raises(ValueError):
        storage.resolve_path("/etc/passwd")


def test_deterministic_storage_keys() -> None:
    assert document_source_key("s1", "d1", "/tmp/lec01.pptx") == (
        "subjects/s1/docs/d1/source/source.pptx"
    )
    assert asset_image_key("s1", "d1", 12, 2) == (
        "subjects/s1/docs/d1/assets/page_0012_asset_002.png"
    )


def test_noop_vision_provider_returns_none() -> None:
    provider = NoOpVisionProvider()
    assert provider.analyze_image(b"fake-png") is None


def test_orm_metadata_contains_all_expected_tables() -> None:
    expected = {
        "subjects",
        "course_units",
        "documents",
        "pages",
        "chunks",
        "visual_assets",
        "structured_tables",
        "ingestion_jobs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_db_engine_and_session_factory_are_pooled_singletons() -> None:
    from acadmess.db.session import create_db_engine, get_session_factory

    cfg = Settings(database_url="sqlite+pysqlite:///:memory:")
    assert create_db_engine(cfg) is create_db_engine(cfg)
    assert get_session_factory() is get_session_factory()
