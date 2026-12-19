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


def test_local_ngrok_tunnel_is_limited_to_the_mcp_gateway() -> None:
    overlay = (ROOT / "docker-compose.local.yml").read_text()
    ngrok_block = overlay.split("  ngrok-local:\n", 1)[1].split("\nnetworks:\n", 1)[0]
    gateway_config = (ROOT / "docker/local/mcp-gateway.conf").read_text()

    assert "image: ngrok/ngrok:latest" in ngrok_block
    assert "profiles: [local-ngrok]" in ngrok_block
    assert 'container_name: acadmess-local-ngrok' in ngrok_block
    assert '"mcp-gateway:8080"' in ngrok_block
    assert "NGROK_AUTHTOKEN: ${NGROK_AUTHTOKEN:-}" in ngrok_block
    assert "networks: [mcp_edge, egress]" in ngrok_block
    assert "backend" not in ngrok_block
    assert "ports:" not in ngrok_block
    assert "condition: service_started" in ngrok_block
    assert "location ^~ /mcp/" in gateway_config
    assert "location ^~ /.well-known/" in gateway_config
    assert "location / { return 404; }" in gateway_config


def test_local_ocr_models_are_persistent_and_gateway_runs_by_default() -> None:
    overlay = (ROOT / "docker-compose.local.yml").read_text()
    dockerfile = (ROOT / "Dockerfile").read_text()
    app_block = overlay.split("  acadmess:\n", 1)[1].split("\n  acadmess-worker:", 1)[0]
    worker_block = overlay.split("  acadmess-worker:\n", 1)[1].split("\n  mcp-gateway:", 1)[0]
    gateway_block = overlay.split("  mcp-gateway:\n", 1)[1].split("\n  cloudflare-quick:", 1)[0]

    for service_block in (app_block, worker_block):
        assert "./local-data/rapidocr_models:/usr/local/lib/python3.11/site-packages/rapidocr/models" in service_block
    assert "chmod -R a+rwX /usr/local/lib/python3.11/site-packages/rapidocr/models" in dockerfile
    assert "profiles: []" in gateway_block


def test_local_start_is_private_and_cloudflare_tunnel_is_opt_in() -> None:
    overlay = (ROOT / "docker-compose.local.yml").read_text()
    shell_launcher = (ROOT / "start.sh").read_text()
    powershell_launcher = (ROOT / "start.ps1").read_text()
    cmd_launcher = (ROOT / "start.cmd").read_text()

    shell_start = shell_launcher.split("start_local() {", 1)[1].split("\n}\n", 1)[0]
    powershell_start = powershell_launcher.split("{ $_ -in 'start','up' } {", 1)[1].split(
        "\n  }\n  stop", 1
    )[0]

    assert "profiles: []" in overlay.split("  mcp-gateway:\n", 1)[1].split(
        "\n  cloudflare-quick:", 1
    )[0]
    assert "profiles: [local-tunnel]" in overlay.split("  cloudflare-quick:\n", 1)[1].split(
        "\n  ngrok-local:", 1
    )[0]
    assert "tunnel_start" not in shell_start
    assert "Start-Tunnel" not in powershell_start
    assert "ui/connect" in shell_start and "ui/connect" in powershell_start
    assert "ExecutionPolicy Bypass" in cmd_launcher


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
