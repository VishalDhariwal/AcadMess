"""Unit tests for Phase 6 Bearer authentication middleware and evaluation harness."""

import uuid
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.config import Settings
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.models import Citation, RetrievedHit, SearchResponse
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage
from evals.run_eval import evaluate_responses, load_eval_cases


def _auth_client(tmp_path: Path, *, token: str | None, protect_ui: bool = False) -> TestClient:
    storage = LocalFilesystemStorage(tmp_path / "storage")

    class _FakeScalars:
        def all(self):
            return []

    class _FakeSession:
        def scalars(self, _stmt):
            return _FakeScalars()

    @contextmanager
    def _session_provider():
        yield _FakeSession()

    class _StubEmbedder:
        model_name = "BAAI/bge-base-en-v1.5"
        dimension = 768

        def embed_documents(self, texts):
            return [[0.1] * 768 for _ in texts]

        def embed_query(self, _q):
            return [0.1] * 768

    cfg = Settings(
        org_mode=False,
        dev_owner_mode=True,
        public_base_url="http://127.0.0.1:8080",
        storage_root=tmp_path / "storage",
        api_bearer_token=token,
        protect_ui=protect_ui,
    )
    container = ApiContainer(
        settings=cfg,
        session_provider=_session_provider,
        storage=storage,
        retrieval_service=RetrievalService(
            embedding_provider=_StubEmbedder(),
            reranker_provider=NoOpRerankerProvider(),
        ),
    )
    return TestClient(create_app(container=container, mount_mcp=True))


def test_bearer_auth_protects_api_and_mcp_when_configured(tmp_path: Path) -> None:
    client = _auth_client(tmp_path, token="super-secret-token", protect_ui=False)
    with client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/").status_code == 200

        unauth_api = client.get("/api/subjects")
        assert unauth_api.status_code == 401
        assert unauth_api.headers["www-authenticate"] == "Bearer"

        wrong_api = client.get(
            "/api/subjects", headers={"Authorization": "Bearer wrong-token"}
        )
        assert wrong_api.status_code == 401

        unauth_mcp = client.post("/mcp/", json={})
        assert unauth_mcp.status_code == 401

        ok_api = client.get(
            "/api/subjects", headers={"Authorization": "Bearer super-secret-token"}
        )
        assert ok_api.status_code == 200

        authed_mcp = client.post(
            "/mcp/",
            headers={"Authorization": "Bearer super-secret-token"},
            json={},
        )
        assert authed_mcp.status_code != 401


def test_bearer_auth_can_optionally_protect_ui(tmp_path: Path) -> None:
    client = _auth_client(tmp_path, token="ui-secret", protect_ui=True)
    with client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/").status_code == 200
        # Single-user mode allows local dashboard access; the public landing is always open.
        assert client.get("/app").status_code == 200
        assert (
            client.get("/app", headers={"Authorization": "Bearer ui-secret"}).status_code == 200
        )


def test_eval_harness_computes_recall_mrr_and_oos_metrics() -> None:
    cases = load_eval_cases(Path("evals/dataset.example.jsonl"))
    assert len(cases) == 3

    def _hit(doc_title: str, page_num: int) -> RetrievedHit:
        return RetrievedHit(
            hit_id=uuid.uuid4(),
            source_kind="chunk",
            citation=Citation(
                subject_id=uuid.uuid4(),
                subject_code="CS401",
                subject_name="NLP",
                document_id=uuid.uuid4(),
                document_title=doc_title,
                doc_type="slides",
                page_id=uuid.uuid4(),
                page_number=page_num,
            ),
            snippet="...",
            rrf_score=0.03,
            final_score=0.9,
        )

    responses = [
        SearchResponse(
            query=cases[0].query,
            status="ok",
            evidence_strength="high",
            hits=[_hit("Lecture 3 - LSTMs", 14)],  # rank 1 match
        ),
        SearchResponse(
            query=cases[1].query,
            status="ok",
            evidence_strength="medium",
            hits=[_hit("Lecture 2 - Vectors", 1), _hit("Lecture 2 - Vectors", 6)],  # rank 2 match
        ),
        SearchResponse(
            query=cases[2].query,
            status="ok",
            evidence_strength="low",
            hits=[],
        ),
    ]
    summary = evaluate_responses(cases, responses, k=5)
    assert summary.recall_at_k == 1.0
    assert summary.mrr == 0.75
    assert summary.out_of_syllabus_pass_rate == 1.0
