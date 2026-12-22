"""Unit tests for Phase 3 embeddings, reranking, RRF, ambiguity, and retrieval."""

import uuid

from acadmess.db.models import Chunk, StructuredTable, VisualAsset
from acadmess.providers.embeddings import BGE_QUERY_INSTRUCTION, BgeEmbeddingProvider
from acadmess.providers.rerankers import CrossEncoderRerankerProvider, NoOpRerankerProvider
from acadmess.retrieval.indexer import EmbeddingIndexer
from acadmess.retrieval.models import Citation, SearchCandidate
from acadmess.retrieval.scoring import (
    classify_evidence_strength,
    detect_subject_ambiguity,
    reciprocal_rank_fusion,
)
from acadmess.retrieval.search import RetrievalService


class _StubSentenceTransformer:
    def __init__(self) -> None:
        self.seen_inputs: list[object] = []

    def encode(self, inputs, **_kw):
        self.seen_inputs.append(inputs)
        if isinstance(inputs, str):
            return [0.1, 0.2, 0.3]
        return [[0.1, 0.2, 0.3] for _ in inputs]


class _StubCrossEncoder:
    def predict(self, pairs, **_kw):
        return [
            2.0 if ("forget gate" in query.lower() and "forget gate" in text.lower()) else -2.5
            for query, text in pairs
        ]


def _make_citation(code: str, name: str, doc_title: str, page_num: int) -> Citation:
    return Citation(
        subject_id=uuid.uuid5(uuid.NAMESPACE_DNS, code),
        subject_code=code,
        subject_name=name,
        document_id=uuid.uuid5(uuid.NAMESPACE_DNS, f"{code}:{doc_title}"),
        document_title=doc_title,
        doc_type="slides",
        page_id=uuid.uuid5(uuid.NAMESPACE_DNS, f"{code}:{doc_title}:{page_num}"),
        page_number=page_num,
        slide_title=f"Slide {page_num}",
    )


def test_bge_embedding_provider_applies_query_instruction() -> None:
    stub = _StubSentenceTransformer()
    provider = BgeEmbeddingProvider(model=stub, dimension=3)

    q_vec = provider.embed_query("What is TF-IDF?")
    assert q_vec == [0.1, 0.2, 0.3]
    assert stub.seen_inputs[0] == f"{BGE_QUERY_INSTRUCTION}What is TF-IDF?"

    d_vecs = provider.embed_documents(["Passage A", "Passage B"])
    assert len(d_vecs) == 2
    assert stub.seen_inputs[1] == ["Passage A", "Passage B"]


def test_cross_encoder_reranker_maps_logits_to_probabilities() -> None:
    reranker = CrossEncoderRerankerProvider(model=_StubCrossEncoder())
    scores = reranker.score_pairs(
        "How does the forget gate work?",
        ["The forget gate uses a sigmoid layer.", "Unrelated history of parsing."],
    )
    assert scores[0] > 0.85
    assert scores[1] < 0.15


def test_reciprocal_rank_fusion_combines_dense_and_lexical_ranks() -> None:
    scores = reciprocal_rank_fusion(
        [
            [("a", 0.9), ("b", 0.8), ("c", 0.7)],
            [("b", 0.9), ("d", 0.7), ("a", 0.5)],
        ],
        k=60,
    )
    assert scores["b"] > scores["a"] > scores["c"]
    assert scores["b"] > scores["d"]


def test_detect_subject_ambiguity_flags_competing_courses() -> None:
    c1 = SearchCandidate(
        candidate_key="chunk:1",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=_make_citation("CS401", "NLP", "Lec 5", 4),
        snippet="Attention weights",
        scoring_text="Attention weights",
        rrf_score=0.032,
    )
    c2 = SearchCandidate(
        candidate_key="chunk:2",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=_make_citation("CS450", "Deep Learning", "Lec 8", 10),
        snippet="Self-attention layers",
        scoring_text="Self-attention layers",
        rrf_score=0.030,
    )
    ambiguous = detect_subject_ambiguity([c1, c2])
    assert len(ambiguous) == 2
    assert {a.code for a in ambiguous} == {"CS401", "CS450"}

    # Dominant single course does not trigger ambiguity
    c2_weak = c2.model_copy(update={"rrf_score": 0.010})
    assert detect_subject_ambiguity([c1, c2_weak]) == []


def test_retrieval_service_reranks_dedups_pages_and_signals_low_evidence() -> None:
    c_nlp_1 = SearchCandidate(
        candidate_key="chunk:1",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=_make_citation("CS401", "NLP", "Lec 3", 12),
        snippet="Unrelated intro bullet on slide 12.",
        scoring_text="Unrelated intro bullet on slide 12.",
        dense_score=0.81,
        has_visuals=True,
    )
    c_nlp_2 = SearchCandidate(
        candidate_key="chunk:2",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=_make_citation("CS401", "NLP", "Lec 3", 14),
        snippet="The forget gate outputs values between 0 and 1.",
        scoring_text="Forget gate equation and explanation.",
        dense_score=0.75,
        has_equations=True,
    )

    class _StubStore:
        def fetch_material_candidates(self, *_args, **_kw):
            return [c_nlp_1, c_nlp_2], [c_nlp_2]

        def fetch_visual_candidates(self, *_args, **_kw):
            return [], []

    class _StubSess:
        def scalar(self, _stmt):
            return None

    embedder = BgeEmbeddingProvider(model=_StubSentenceTransformer(), dimension=3)
    reranker = CrossEncoderRerankerProvider(model=_StubCrossEncoder())
    service = RetrievalService(
        embedding_provider=embedder,
        reranker_provider=reranker,
        candidate_store=_StubStore(),
    )

    subj_id = uuid.uuid5(uuid.NAMESPACE_DNS, "CS401")
    resp = service.search_materials(_StubSess(), "forget gate", subject_id=subj_id)
    assert resp.status == "ok"
    assert resp.evidence_strength == "high"
    assert resp.hits[0].citation.page_number == 14
    assert resp.hits[0].has_equations is True

    # Out-of-syllabus query -> reranker gives low scores -> evidence_strength == "none"
    off_topic = service.search_materials(
        _StubSess(), "quantum entanglement", subject_id=subj_id
    )
    assert off_topic.evidence_strength == "none"
    assert off_topic.guidance is not None


def test_retrieval_service_returns_no_results_cleanly() -> None:
    class _EmptyStore:
        def fetch_material_candidates(self, *_args, **_kw):
            return [], []

        def fetch_visual_candidates(self, *_args, **_kw):
            return [], []

    class _StubSess:
        pass

    service = RetrievalService(
        embedding_provider=BgeEmbeddingProvider(model=_StubSentenceTransformer(), dimension=3),
        reranker_provider=NoOpRerankerProvider(),
        candidate_store=_EmptyStore(),
    )
    resp = service.search_materials(_StubSess(), "anything")
    assert resp.status == "no_results"
    assert resp.evidence_strength == "none"


def test_embedding_indexer_skips_empty_visual_assets_and_embeds_ready_rows() -> None:
    chunk = Chunk(
        id=uuid.uuid4(),
        page_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        chunk_index=0,
        chunk_type="text",
        content="TF-IDF weighting",
        contextual_text="[Course: CS401] TF-IDF weighting",
    )
    table = StructuredTable(
        id=uuid.uuid4(),
        page_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        table_index=0,
        caption="Metrics",
        headers_json=["Metric"],
        rows_json=[["F1"]],
        markdown_table="| Metric |\n| --- |\n| F1 |",
        summary_text="Columns: Metric. Rows: 1",
    )
    asset_empty = VisualAsset(
        id=uuid.uuid4(),
        page_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        asset_index=0,
        asset_type="diagram",
        description="",
        image_storage_key="k1",
    )
    asset_described = VisualAsset(
        id=uuid.uuid4(),
        page_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        asset_index=1,
        asset_type="diagram",
        title="Transformer",
        description="Multi-head self-attention block",
        image_storage_key="k2",
    )

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSess:
        def scalars(self, stmt):
            sql = str(stmt)
            if "FROM chunks" in sql:
                return _FakeScalars([chunk])
            if "FROM structured_tables" in sql:
                return _FakeScalars([table])
            return _FakeScalars([asset_empty, asset_described])

        def flush(self):
            pass

    indexer = EmbeddingIndexer(
        BgeEmbeddingProvider(model=_StubSentenceTransformer(), dimension=3)
    )
    stats = indexer.backfill(_FakeSess())
    assert stats.chunks_embedded == 1
    assert stats.tables_embedded == 1
    assert stats.assets_embedded == 1
    assert chunk.embedding == [0.1, 0.2, 0.3]
    assert table.embedding == [0.1, 0.2, 0.3]
    assert asset_empty.embedding is None
    assert asset_described.embedding == [0.1, 0.2, 0.3]
    assert classify_evidence_strength([], reranker_active=False) == "none"


def test_retrieval_service_limits_rerank_pool_to_13() -> None:
    seen_counts: list[int] = []

    class _CountingReranker:
        is_active = True

        def score_pairs(self, _query: str, texts: list[str]) -> list[float]:
            seen_counts.append(len(texts))
            return [0.9 for _ in texts]

    cands = [
        SearchCandidate(
            candidate_key=f"chunk:{i}",
            source_kind="chunk",
            item_id=uuid.uuid4(),
            citation=_make_citation("CS401", "NLP", "Lec 1", i + 1),
            snippet=f"Passages {i}",
            scoring_text=f"Passages {i}",
            dense_score=0.9 - i * 0.01,
        )
        for i in range(25)
    ]

    class _StubStore:
        def fetch_material_candidates(self, *_args, **_kw):
            return cands, []

        def fetch_visual_candidates(self, *_args, **_kw):
            return [], []

    class _StubSess:
        def scalar(self, _stmt):
            return None

    svc = RetrievalService(
        embedding_provider=type(
            "_E",
            (),
            {"model_name": "bge", "dimension": 3, "embed_query": lambda *_: [0.1, 0.2, 0.3]},
        )(),
        reranker_provider=_CountingReranker(),
        candidate_store=_StubStore(),
    )
    svc.search_materials(_StubSess(), "test query", limit=8)
    assert seen_counts == [13]
