"""Regression checks for Pass 1 auth, worker, and container hardening."""

import os
import stat
import subprocess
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


def test_local_tunnel_launcher_selects_provider_and_persists_discovered_url(tmp_path: Path) -> None:
    launcher = ROOT / "start.sh"
    fake_docker = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$COMPOSE_CALLS"
if [[ "$*" == *"logs"* && "$*" == *"ngrok-local"* ]]; then
  printf '%s\\n' 'lvl=info msg="started tunnel" url=https://assigned.ngrok-free.app'
elif [[ "$*" == *"logs"* && "$*" == *"cloudflare-quick"* ]]; then
  printf '%s\\n' 'INF Quick Tunnel ready at https://random.trycloudflare.com'
fi
"""

    for name, token, expected_url, active_provider in (
        ("ngrok", "test-authtoken-secret", "https://assigned.ngrok-free.app", "ngrok-local"),
        ("cloudflare", "", "https://random.trycloudflare.com", "cloudflare-quick"),
    ):
        root = tmp_path / name
        bin_dir = root / "bin"
        bin_dir.mkdir(parents=True)
        (root / "start.sh").write_text(launcher.read_text())
        env_lines = [
            "POSTGRES_PASSWORD=" + "p" * 40,
            "ACADMESS_SESSION_SECRET=" + "s" * 40,
            "ACADMESS_PUBLIC_BASE_URL=http://localhost:8000",
        ]
        if token:
            env_lines.append("NGROK_AUTHTOKEN=" + token)
        (root / ".env.local").write_text("\n".join(env_lines) + "\n")
        docker = bin_dir / "docker"
        docker.write_text(fake_docker)
        docker.chmod(0o755)
        calls_file = root / "compose-calls.log"
        environment = os.environ.copy()
        environment.pop("NGROK_AUTHTOKEN", None)
        environment["PATH"] = str(bin_dir) + os.pathsep + environment["PATH"]
        environment["COMPOSE_CALLS"] = str(calls_file)

        result = subprocess.run(
            ["bash", str(root / "start.sh"), "tunnel-start"],
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        assert expected_url + "/mcp/" in result.stdout
        if token:
            assert token not in result.stdout + result.stderr
        assert (root / ".env.tunnel").read_text() == (
            "ACADMESS_PUBLIC_BASE_URL=" + expected_url + "\n"
        )
        assert stat.S_IMODE((root / ".env.local").stat().st_mode) == 0o600
        calls = calls_file.read_text()
        assert "up -d mcp-gateway " + active_provider in calls
        inactive_provider = "cloudflare-quick" if token else "ngrok-local"
        assert "up -d mcp-gateway " + inactive_provider not in calls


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
