"""Regression checks for local setup, OCR backend selection, and ingestion UI state."""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.api.ui.data import PortalSnapshot, doc_processing_label, is_doc_published
from acadmess.api.ui.pages_portal import _render_materials_card
from acadmess.config import Settings
from acadmess.db.models import IngestionJob
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.storage.local import LocalFilesystemStorage


def test_ingestion_stage_updates_commit_independently(tmp_path) -> None:
    job_id = uuid.uuid4()
    saved_job = IngestionJob(id=job_id, status="queued", stage="queued")
    committed_stages: list[str] = []

    class ProgressSession:
        def get(self, _model, requested_id):
            return saved_job if requested_id == job_id else None

    @contextmanager
    def progress_session_provider():
        yield ProgressSession()
        committed_stages.append(saved_job.stage)

    service = IngestionService(
        storage=LocalFilesystemStorage(tmp_path / "storage"),
        pptx_parser=object(),
        pdf_parser=object(),
        docx_parser=object(),
        progress_session_provider=progress_session_provider,
    )
    job = IngestionJob(id=job_id, status="queued", stage="queued")
    main_session = SimpleNamespace(new=set())

    service._commit_job_stage(main_session, job, "parsing")
    assert saved_job.status == "running"
    assert saved_job.progress_pct == 25

    service._commit_job_stage(main_session, job, "embedding")
    assert saved_job.progress_pct == 75

    service._commit_job_stage(main_session, job, "done")
    assert saved_job.status == "completed"
    assert saved_job.progress_pct == 100
    assert committed_stages == ["parsing", "embedding", "done"]


def test_material_badges_reflect_ingestion_lifecycle() -> None:
    ctx = SimpleNamespace(
        active_workspace=None,
        user=None,
        can_edit_courses=False,
    )
    states = {
        "queued": "Queued",
        "pending": "Queued",
        "processing": "Processing",
        "running": "Processing",
        "failed": "Failed",
    }

    for state, label in states.items():
        doc = SimpleNamespace(
            id=uuid.uuid4(),
            title="Lecture notes",
            source_filename="notes.pdf",
            doc_type="pdf",
            created_at=datetime.now(UTC),
            subject=SimpleNamespace(code="CS101", name="Computer Science"),
            is_published=True,
            ingestion_status=state,
            version_number=1,
        )
        rendered = _render_materials_card(ctx, PortalSnapshot(docs=[doc]))

        assert f'<span class="badge type">{label}</span>' in rendered
        assert '<span class="badge pub">' not in rendered
        assert doc_processing_label(doc) == label
        assert not is_doc_published(doc)

    ready_published = SimpleNamespace(ingestion_status="ready", is_published=True)
    ready_draft = SimpleNamespace(ingestion_status="ready", is_published=False)
    assert doc_processing_label(ready_published) is None
    assert is_doc_published(ready_published)
    assert not is_doc_published(ready_draft)


def test_pdf_converter_selects_onnx_rapidocr_backend(monkeypatch) -> None:
    import docling.datamodel.pipeline_options as pipeline_options
    import docling.document_converter as document_converter

    captured: dict[str, object] = {}

    class FakePdfPipelineOptions:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    class FakeRapidOcrOptions:
        def __init__(self, *, backend):
            self.backend = backend

    class FakeDocumentConverter:
        def __init__(self, **kwargs):
            captured["converter_options"] = kwargs

    class FakePdfFormatOption:
        def __init__(self, *, pipeline_options):
            captured["pipeline_options"] = pipeline_options

    monkeypatch.setattr(pipeline_options, "PdfPipelineOptions", FakePdfPipelineOptions)
    monkeypatch.setattr(pipeline_options, "RapidOcrOptions", FakeRapidOcrOptions)
    monkeypatch.setattr(document_converter, "DocumentConverter", FakeDocumentConverter)
    monkeypatch.setattr(document_converter, "PdfFormatOption", FakePdfFormatOption)

    PdfParser()._get_converter()

    assert captured["do_ocr"] is True
    assert captured["ocr_options"].backend == "onnxruntime"


def test_saved_ngrok_autostarts_and_oauth_metadata_uses_live_base_url(monkeypatch) -> None:
    settings = Settings(
        _env_file=None,
        deployment_mode="local",
        org_mode=False,
        dev_owner_mode=False,
        session_secret="0123456789abcdef0123456789abcdef",
        database_url="postgresql+psycopg://acadmess:0123456789abcdef0123456789abcdef@postgres/acadmess",
        public_base_url="http://localhost:8000",
    )
    monkeypatch.setattr("acadmess.api.app.load_saved_ngrok_token", lambda _settings: "saved-token")
    monkeypatch.setattr(
        "acadmess.api.app.start_ngrok_tunnel",
        lambda _token: "https://assigned.ngrok-free.dev",
    )
    monkeypatch.setattr("acadmess.api.app.stop_ngrok_tunnel", lambda: None)
    app = create_app(container=ApiContainer(settings=settings))

    with TestClient(app) as client:
        assert settings.public_base_url == "https://assigned.ngrok-free.dev"
        oauth_metadata = client.get("/.well-known/oauth-authorization-server").json()
        resource_metadata = client.get(
            "/.well-known/oauth-protected-resource/mcp"
        ).json()

    assert oauth_metadata["issuer"] == "https://assigned.ngrok-free.dev/"
    assert oauth_metadata["authorization_endpoint"] == (
        "https://assigned.ngrok-free.dev/authorize"
    )
    assert resource_metadata["resource"] == "https://assigned.ngrok-free.dev/mcp"
    assert resource_metadata["authorization_servers"] == [
        "https://assigned.ngrok-free.dev/"
    ]
    from mcp.server.transport_security import TransportSecurityMiddleware

    ts_mw = TransportSecurityMiddleware(app.state.mcp_transport_security)
    assert ts_mw._validate_host("assigned.ngrok-free.dev") is True
    assert "assigned.ngrok-free.dev" in app.state.mcp_transport_security.allowed_hosts


def test_materials_card_paginates_and_legacy_routes_redirect() -> None:
    from acadmess.api.ui.pages_portal import (
        portal_materials_redirect,
        portal_subjects_redirect,
    )

    ctx = SimpleNamespace(
        active_workspace=None,
        user=None,
        can_edit_courses=False,
    )
    docs = [
        SimpleNamespace(
            id=uuid.uuid4(),
            title=f"Lecture {i}",
            source_filename=f"lecture_{i}.pdf",
            doc_type="slides",
            created_at=datetime.now(UTC),
            subject=SimpleNamespace(code="CS101", name="Computer Science"),
            is_published=True,
            ingestion_status="ready",
            version_number=1,
        )
        for i in range(1, 6)
    ]

    rendered = _render_materials_card(
        ctx,
        PortalSnapshot(docs=docs),
        page=2,
        per_page=2,
    )
    assert "Lecture 3" in rendered
    assert "Lecture 4" in rendered
    assert "Lecture 1" not in rendered
    assert "Lecture 5" not in rendered
    assert "Showing 3&ndash;4 of 5" in rendered
    assert "&larr; Prev" in rendered
    assert "Next &rarr;" in rendered

    subj_redir = portal_subjects_redirect()
    mat_redir = portal_materials_redirect(q="linear")
    assert subj_redir.status_code == 302
    assert subj_redir.headers["location"] == "/app"
    assert mat_redir.status_code == 302
    assert mat_redir.headers["location"] == "/app?q=linear#materials"
