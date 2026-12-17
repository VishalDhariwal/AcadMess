"""Regression checks for Pass 1 auth, worker, and container hardening."""

import uuid
from pathlib import Path

from acadmess.ingestion.worker import QueuedIngestionTask

ROOT = Path(__file__).resolve().parents[2]


def test_queued_ingestion_task_round_trips_through_database_payload() -> None:
    task = QueuedIngestionTask(
        job_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        subject_code="CS401",
        university="Example University",
        unit_order=3,
        doc_type="slides",
        doc_order=2,
        title="Lecture 2",
        is_published=False,
        parent_document_id=uuid.uuid4(),
        source_storage_key="workspace/document.pdf",
        source_filename="lecture.pdf",
        workspace_id=uuid.uuid4(),
        uploaded_by_user_id=uuid.uuid4(),
        render_pages=False,
        embed=False,
        force=True,
    )

    assert QueuedIngestionTask.from_payload(task.as_payload()) == task


def test_production_compose_does_not_publish_postgres_and_local_overlay_is_loopback_only() -> None:
    compose = (ROOT / "docker-compose.yml").read_text()
    postgres_block = compose.split("  postgres:\n", 1)[1].split("\n  libreoffice:", 1)[0]
    dev_overlay = (ROOT / "docker-compose.dev.yml").read_text()

    assert "ports:" not in postgres_block
    assert "127.0.0.1:${POSTGRES_PORT:-5433}:5432" in dev_overlay
    assert "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-}" in postgres_block
    assert "acadmess_pgdata:/var/lib/postgresql/data" in postgres_block


def test_api_and_worker_containers_drop_capabilities_and_run_as_non_root() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    app_block = compose.split("  acadmess:\n", 1)[1].split("\n  acadmess-worker:", 1)[0]
    worker_block = compose.split("  acadmess-worker:\n", 1)[1].split("\nvolumes:", 1)[0]

    assert "USER acadmess:acadmess" in dockerfile
    for service_block in (app_block, worker_block):
        assert 'user: "10001:10001"' in service_block
        assert "cap_drop: [ALL]" in service_block
        assert "no-new-privileges:true" in service_block
    assert "command: [\"acadmess\", \"worker\", \"run\"]" in worker_block


def test_cli_configuration_info_redacts_database_password(monkeypatch, capsys) -> None:
    from acadmess import cli
    from acadmess.config import Settings

    password = "private-database-password"
    settings = Settings(
        _env_file=None,
        database_url=f"postgresql+psycopg://acadmess:{password}@db.example.com/acadmess",
    )
    monkeypatch.setattr(cli, "get_settings", lambda: settings)

    cli.info()

    assert password not in capsys.readouterr().out
