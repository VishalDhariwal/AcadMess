"""Unit tests for Phase 14 bounded async IngestionWorker, /api/jobs polling, and quotas."""

import threading
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.config import Settings
from acadmess.db.models import (
    Document,
    IngestionJob,
    Page,
    Subject,
    Workspace,
)
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    page.insert_text((40, 60), text, fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def _build_async_env(
    tmp_path: Path,
    *,
    max_upload_mb: int = 25,
    max_docs: int = 25,
    failing_parser: bool = False,
):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    ws = Workspace(
        id=uuid.uuid4(),
        slug="personal-test",
        name="Personal Test",
        kind="personal",
        max_storage_bytes=100 * 1024 * 1024,
        max_documents=max_docs,
        max_pages=1000,
        is_active=True,
    )
    subj = Subject(
        id=uuid.uuid4(),
        workspace_id=ws.id,
        university=ws.name,
        code="CS101",
        name="Intro CS",
        aliases=[],
        syllabus_json={},
    )

    lock = threading.Lock()
    state: dict[str, list] = {
        "workspaces": [ws],
        "subjects": [subj],
        "docs": [],
        "pages": [],
        "jobs": [],
    }

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeExec:
        def __init__(self, rows):
            self._rows = rows

        def one(self):
            return self._rows[0]

    class _FakeSess:
        def scalar(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            vals = list(params.values())
            with lock:
                if "FROM workspaces" in sql:
                    return ws if ws.id in vals or ws.slug in vals else None
                if "FROM subjects" in sql:
                    for s in state["subjects"]:
                        if s.code in vals or s.id in vals:
                            return s
                    return None
                if "FROM documents" in sql:
                    for v in vals:
                        for d in state["docs"]:
                            if d.id == v:
                                return d
                    return None
                if "FROM ingestion_jobs" in sql:
                    for v in vals:
                        for j in state["jobs"]:
                            if j.id == v:
                                return j
                    return None
                return None

        def scalars(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            vals = list(params.values())
            with lock:
                if "FROM subjects" in sql:
                    return _FakeScalars([s for s in state["subjects"] if s.code in vals])
                if "FROM documents" in sql:
                    if "WHERE documents.version_group_id" in sql:
                        gid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                        rows = [d for d in state["docs"] if d.version_group_id == gid]
                        rows.sort(key=lambda d: d.version_number, reverse=True)
                        return _FakeScalars(rows)
                    return _FakeScalars(list(state["docs"]))
                if "FROM ingestion_jobs" in sql:
                    return _FakeScalars(list(reversed(state["jobs"])))
                return _FakeScalars([])

        def execute(self, stmt):
            sql = str(stmt)
            with lock:
                if "documents.file_size_bytes" in sql and "documents.total_pages" in sql:
                    docs = [d for d in state["docs"] if d.workspace_id == ws.id]
                    return _FakeExec(
                        [
                            (
                                sum(d.file_size_bytes for d in docs),
                                len(docs),
                                sum(d.total_pages for d in docs),
                            )
                        ]
                    )
                return _FakeExec([])

        def add(self, obj):
            with lock:
                if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                    obj.id = uuid.uuid4()
                if isinstance(obj, Document):
                    obj.subject = subj
                    obj.unit = None
                    obj.pages = []
                    obj.created_at = datetime.now(UTC)
                    state["docs"].append(obj)
                elif isinstance(obj, Page):
                    obj.tables = []
                    obj.visual_assets = []
                    obj.chunks = []
                    parent = next((d for d in state["docs"] if d.id == obj.document_id), None)
                    if parent is not None:
                        parent.pages.append(obj)
                    state["pages"].append(obj)
                elif isinstance(obj, IngestionJob):
                    obj.created_at = datetime.now(UTC)
                    obj.document = next(
                        (d for d in state["docs"] if d.id == obj.document_id), None
                    )
                    state["jobs"].append(obj)

        def flush(self):
            pass

    @contextmanager
    def _session_provider():
        yield _FakeSess()

    class _StubEmbedder:
        model_name = "BAAI/bge-base-en-v1.5"
        dimension = 768

        def embed_documents(self, texts):
            return [[0.1] * 768 for _ in texts]

        def embed_query(self, _q):
            return [0.1] * 768

    class _BrokenPdfParser(PdfParser):
        def parse(self, *args, **kwargs):
            raise RuntimeError("corrupt PDF stream")

    pdf_parser = (
        _BrokenPdfParser(use_docling=False)
        if failing_parser
        else PdfParser(use_docling=False)
    )
    ingestion_svc = IngestionService(
        storage=storage,
        pptx_parser=PptxParser(),
        pdf_parser=pdf_parser,
        docx_parser=DocxParser(pdf_parser=pdf_parser),
    )
    cfg = Settings(
        org_mode=False,
        dev_owner_mode=True,
        public_base_url="http://127.0.0.1:8080",
        storage_root=tmp_path / "storage",
        max_upload_mb=max_upload_mb,
        ingestion_workers=1,
    )
    container = ApiContainer(
        settings=cfg,
        session_provider=_session_provider,
        storage=storage,
        ingestion_service=ingestion_svc,
        embedding_provider=_StubEmbedder(),
        retrieval_service=RetrievalService(
            embedding_provider=_StubEmbedder(),
            reranker_provider=NoOpRerankerProvider(),
        ),
    )
    return TestClient(create_app(container=container, mount_mcp=False)), state


def _poll_job(client: TestClient, job_id: str) -> dict:
    for _ in range(50):
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in {"completed", "failed"}:
            return data
        time.sleep(0.05)
    raise AssertionError("Background ingestion job did not finish in time.")


def test_async_upload_and_version_enqueue_202_and_complete(tmp_path: Path) -> None:
    client, state = _build_async_env(tmp_path)

    with client:
        up1 = client.post(
            "/api/documents/upload",
            data={
                "subject_code": "CS101",
                "university": "Personal Test",
                "async_mode": "true",
                "is_published": "true",
            },
            files={"file": ("lec01.pdf", _pdf_bytes("Hello async v1"), "application/pdf")},
        )
        assert up1.status_code == 202
        job1 = up1.json()
        assert job1["status"] == "queued"

        done1 = _poll_job(client, job1["job_id"])
        assert done1["status"] == "completed"
        assert done1["stage"] == "done"
        assert done1["total_pages"] == 1

        # Upload v2 asynchronously -> stays Draft while v1 stays live
        v1_id = done1["document_id"]
        up2 = client.post(
            f"/api/documents/{v1_id}/versions",
            data={"async_mode": "true"},
            files={"file": ("lec01_v2.pdf", _pdf_bytes("Hello async v2"), "application/pdf")},
        )
        assert up2.status_code == 202
        done2 = _poll_job(client, up2.json()["job_id"])
        assert done2["status"] == "completed"

        docs_by_id = {str(d.id): d for d in state["docs"]}
        assert docs_by_id[v1_id].is_published is True
        assert docs_by_id[done2["document_id"]].is_published is False
        assert docs_by_id[done2["document_id"]].version_number == 2

        jobs_list = client.get("/api/jobs")
        assert jobs_list.status_code == 200
        assert len(jobs_list.json()) >= 2


def test_async_worker_records_failure_cleanly(tmp_path: Path) -> None:
    client, state = _build_async_env(tmp_path, failing_parser=True)

    with client:
        up = client.post(
            "/api/documents/upload",
            data={"subject_code": "CS101", "university": "Personal Test", "async_mode": "true"},
            files={"file": ("bad.pdf", b"%PDF-broken", "application/pdf")},
        )
        assert up.status_code == 415
        assert "malformed" in up.json()["detail"].lower()
        assert state["docs"] == []


def test_upload_enforces_max_size_and_workspace_quota(tmp_path: Path) -> None:
    client, _state = _build_async_env(tmp_path, max_upload_mb=0, max_docs=1)
    with client:
        too_big = client.post(
            "/api/documents/upload",
            data={"subject_code": "CS101", "university": "Personal Test", "async_mode": "true"},
            files={"file": ("lec.pdf", _pdf_bytes("Over 0 MB"), "application/pdf")},
        )
        assert too_big.status_code == 413

    client2, _state2 = _build_async_env(tmp_path / "q2", max_upload_mb=25, max_docs=1)
    with client2:
        ok = client2.post(
            "/api/documents/upload",
            data={"subject_code": "CS101", "university": "Personal Test"},
            files={"file": ("one.pdf", _pdf_bytes("First doc"), "application/pdf")},
        )
        assert ok.status_code == 201

        over_docs = client2.post(
            "/api/documents/upload",
            data={"subject_code": "CS101", "university": "Personal Test", "async_mode": "true"},
            files={"file": ("two.pdf", _pdf_bytes("Second doc"), "application/pdf")},
        )
        assert over_docs.status_code == 403
        assert "document limit" in over_docs.text


def test_container_caches_ingestion_service_per_embed_flag(monkeypatch) -> None:
    calls: list[bool] = []

    def fake_build(settings, *, with_embeddings: bool = True, progress_session_provider=None):
        calls.append(with_embeddings)
        return object()

    monkeypatch.setattr("acadmess.api.deps.build_ingestion_service", fake_build)
    container = ApiContainer(settings=Settings())

    svc_embed_1 = container.get_ingestion_service(with_embeddings=True)
    svc_embed_2 = container.get_ingestion_service(with_embeddings=True)
    svc_no_embed = container.get_ingestion_service(with_embeddings=False)

    assert svc_embed_1 is svc_embed_2
    assert svc_no_embed is not svc_embed_1
    assert calls == [True, False]

