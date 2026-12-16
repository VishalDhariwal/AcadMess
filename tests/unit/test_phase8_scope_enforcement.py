"""Security tests for Phase 8 AccessPolicy, semester/university/draft isolation, and IDOR."""

import io
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from PIL import Image as PILImage

from acadmess.auth import AccessDeniedError, AccessPolicy, AccessScope, hash_password
from acadmess.config import Settings
from acadmess.db.models import (
    CourseUnit,
    Document,
    Enrollment,
    Page,
    SemesterCourse,
    Subject,
    User,
    VisualAsset,
)
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.models import Citation, SearchCandidate
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _webp_bytes() -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", (20, 20), color=(40, 100, 180)).save(buf, format="WEBP")
    return buf.getvalue()


def test_stdio_requires_explicit_owner_opt_in_or_user_email() -> None:
    cfg_closed = Settings(env_mode="dev", stdio_owner_mode=False)
    with pytest.raises(AccessDeniedError, match="ACADMESS_STDIO_OWNER_MODE"):
        AccessPolicy.validate_stdio_access(cfg_closed, user_email=None)

    # Scoped user email works even when owner mode is disabled
    AccessPolicy.validate_stdio_access(cfg_closed, user_email="s5@uni.edu")

    cfg_owner = Settings(env_mode="dev", stdio_owner_mode=True)
    AccessPolicy.validate_stdio_access(cfg_owner, user_email=None)


def test_access_policy_enforces_strict_current_semester_and_active_user() -> None:
    user_id = uuid.uuid4()
    sem5_core_id = uuid.uuid4()
    sem5_elec_id = uuid.uuid4()
    sem1_id = uuid.uuid4()
    other_uni_id = uuid.uuid4()

    student = User(
        id=user_id,
        email="sem5@uni.edu",
        password_hash=hash_password("secret123"),
        full_name="Sem 5 Student",
        role="student",
        university="UniA",
        program="CSE",
        current_semester=5,
        is_active=True,
    )
    s_sem5 = Subject(
        id=sem5_core_id, university="UniA", code="CS501", name="NLP", aliases=[], syllabus_json={}
    )
    s_elec = Subject(
        id=sem5_elec_id,
        university="UniA",
        code="CS590",
        name="Vision",
        aliases=[],
        syllabus_json={},
    )
    s_sem1 = Subject(
        id=sem1_id, university="UniA", code="CS101", name="Intro C", aliases=[], syllabus_json={}
    )
    s_other = Subject(
        id=other_uni_id,
        university="UniB",
        code="CS501",
        name="Other NLP",
        aliases=[],
        syllabus_json={},
    )

    enr_rows = [
        (Enrollment(user_id=user_id, subject_id=sem5_core_id, status="active"), s_sem5),
        (Enrollment(user_id=user_id, subject_id=sem5_elec_id, status="active"), s_elec),
        (Enrollment(user_id=user_id, subject_id=sem1_id, status="active"), s_sem1),
        (Enrollment(user_id=user_id, subject_id=other_uni_id, status="active"), s_other),
    ]
    offerings = [
        SemesterCourse(
            university="UniA",
            program="CSE",
            semester=5,
            subject_id=sem5_core_id,
            is_elective=False,
        ),
        SemesterCourse(
            university="UniA",
            program="CSE",
            semester=5,
            subject_id=sem5_elec_id,
            is_elective=True,
        ),
        SemesterCourse(
            university="UniA",
            program="CSE",
            semester=1,
            subject_id=sem1_id,
            is_elective=False,
        ),
    ]

    class _FakeExec:
        def __init__(self, data):
            self._data = data

        def all(self):
            return self._data

    class _FakeSess:
        def scalar(self, _stmt):
            return student

        def execute(self, _stmt):
            return _FakeExec(enr_rows)

        def scalars(self, _stmt):
            return _FakeExec(offerings)

    scope = AccessPolicy.resolve_scope_for_user(_FakeSess(), user_id)
    assert scope.is_admin is False
    assert scope.allowed_subject_ids == frozenset({sem5_core_id, sem5_elec_id})
    assert scope.allows_subject(sem1_id) is False
    assert scope.allows_subject(other_uni_id) is False

    student.is_active = False
    with pytest.raises(AccessDeniedError, match="inactive"):
        AccessPolicy.resolve_scope_for_user(_FakeSess(), user_id)


def _build_multi_semester_handler(tmp_path: Path):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    sem5_id = uuid.uuid4()
    sem1_id = uuid.uuid4()
    other_uni_id = uuid.uuid4()

    subj_sem5 = Subject(
        id=sem5_id,
        university="UniA",
        code="CSET245",
        name="Image Segmentation",
        aliases=[],
        syllabus_json={},
    )
    subj_sem1 = Subject(
        id=sem1_id,
        university="UniA",
        code="CS101",
        name="Intro Programming",
        aliases=[],
        syllabus_json={},
    )
    subj_other = Subject(
        id=other_uni_id,
        university="UniB",
        code="CSET245",
        name="Other Uni Course",
        aliases=[],
        syllabus_json={},
    )

    u5 = CourseUnit(id=uuid.uuid4(), subject_id=sem5_id, unit_order=1, title="U-Net")
    u1 = CourseUnit(id=uuid.uuid4(), subject_id=sem1_id, unit_order=1, title="Loops")

    doc5_pub_id = uuid.uuid4()
    doc5_draft_id = uuid.uuid4()
    doc1_id = uuid.uuid4()

    p5_pub_id = uuid.uuid4()
    p5_draft_id = uuid.uuid4()
    p1_id = uuid.uuid4()
    a1_id = uuid.uuid4()

    storage.save_bytes("p5.webp", _webp_bytes())
    storage.save_bytes("p5_draft.webp", _webp_bytes())
    storage.save_bytes("p1.webp", _webp_bytes())
    storage.save_bytes("a1.png", _webp_bytes())

    a1 = VisualAsset(
        id=a1_id,
        page_id=p1_id,
        document_id=doc1_id,
        subject_id=sem1_id,
        asset_index=0,
        asset_type="diagram",
        description="Sem 1 flowchart",
        image_storage_key="a1.png",
        confidence="high",
    )
    p5_pub = Page(
        id=p5_pub_id,
        document_id=doc5_pub_id,
        page_number=1,
        slide_title="U-Net Architecture",
        raw_text="Skip connections",
        clean_markdown="# U-Net",
        rendered_image_key="p5.webp",
        has_visuals=True,
        has_tables=False,
        has_equations=False,
        tables=[],
        visual_assets=[],
    )
    p5_draft = Page(
        id=p5_draft_id,
        document_id=doc5_draft_id,
        page_number=1,
        slide_title="Unpublished Exam Hints",
        raw_text="Draft only",
        clean_markdown="# Draft",
        rendered_image_key="p5_draft.webp",
        has_visuals=False,
        has_tables=False,
        has_equations=False,
        tables=[],
        visual_assets=[],
    )
    p1 = Page(
        id=p1_id,
        document_id=doc1_id,
        page_number=1,
        slide_title="While Loops",
        raw_text="First year C loop",
        clean_markdown="# While Loops",
        rendered_image_key="p1.webp",
        has_visuals=True,
        has_tables=False,
        has_equations=False,
        tables=[],
        visual_assets=[a1],
    )

    doc5_pub = Document(
        id=doc5_pub_id,
        subject_id=sem5_id,
        unit_id=u5.id,
        doc_order=1,
        title="Sem5 Published Slides",
        doc_type="slides",
        source_filename="s5.pptx",
        source_mime_type="application/pptx",
        file_sha256="h5",
        source_storage_key="s5",
        total_pages=1,
        ingestion_status="ready",
        is_published=True,
        subject=subj_sem5,
        unit=u5,
        pages=[p5_pub],
    )
    doc5_draft = Document(
        id=doc5_draft_id,
        subject_id=sem5_id,
        unit_id=u5.id,
        doc_order=2,
        title="Sem5 Draft Slides",
        doc_type="slides",
        source_filename="s5d.pptx",
        source_mime_type="application/pptx",
        file_sha256="h5d",
        source_storage_key="s5d",
        total_pages=1,
        ingestion_status="ready",
        is_published=False,
        subject=subj_sem5,
        unit=u5,
        pages=[p5_draft],
    )
    doc1 = Document(
        id=doc1_id,
        subject_id=sem1_id,
        unit_id=u1.id,
        doc_order=1,
        title="Sem1 Intro Slides",
        doc_type="slides",
        source_filename="s1.pptx",
        source_mime_type="application/pptx",
        file_sha256="h1",
        source_storage_key="s1",
        total_pages=1,
        ingestion_status="ready",
        is_published=True,
        subject=subj_sem1,
        unit=u1,
        pages=[p1],
    )

    subj_sem5.units = [u5]
    subj_sem5.documents = [doc5_pub, doc5_draft]
    subj_sem1.units = [u1]
    subj_sem1.documents = [doc1]
    subj_other.units = []
    subj_other.documents = []
    p5_pub.document = doc5_pub
    p5_draft.document = doc5_draft
    p1.document = doc1
    a1.page = p1

    subjects_by_id = {sem5_id: subj_sem5, sem1_id: subj_sem1, other_uni_id: subj_other}
    docs_by_id = {doc5_pub_id: doc5_pub, doc5_draft_id: doc5_draft, doc1_id: doc1}
    pages_by_id = {p5_pub_id: p5_pub, p5_draft_id: p5_draft, p1_id: p1}

    class _FakeExec:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSess:
        def scalar(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM visual_assets" in sql:
                return a1
            if "FROM pages" in sql:
                for val in params.values():
                    if isinstance(val, uuid.UUID) and val in pages_by_id:
                        return pages_by_id[val]
                return p1
            if "FROM documents" in sql:
                for val in params.values():
                    if isinstance(val, uuid.UUID) and val in docs_by_id:
                        return docs_by_id[val]
                return None
            if "FROM subjects" in sql:
                # Simulate SQL filtering on code/id/allowed_subject_ids
                for val in params.values():
                    if isinstance(val, uuid.UUID) and val in subjects_by_id:
                        return subjects_by_id[val]
                code_val = next((v for v in params.values() if v in {"CS101", "CSET245"}), None)
                if code_val == "CS101":
                    # Check if allowed_subject_ids excluded sem1_id
                    if "subjects.id IN" in sql and not any(
                        isinstance(v, list | tuple | set | frozenset) and sem1_id in v
                        for v in params.values()
                    ):
                        return None
                    return subj_sem1
                if code_val == "CSET245":
                    return subj_sem5
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM subjects" in sql:
                # Respect allowed_subject_ids IN filter
                in_vals = [
                    set(v) if isinstance(v, list | tuple | set | frozenset) else {v}
                    for k, v in params.items()
                    if "id" in k
                ]
                uni_filter = next((v for k, v in params.items() if "university" in k), None)
                code_filter = next((v for k, v in params.items() if "code" in k), None)
                out = []
                for sid, subj in subjects_by_id.items():
                    if uni_filter and subj.university != uni_filter:
                        continue
                    if code_filter and subj.code != code_filter:
                        continue
                    if in_vals and not any(sid in s for s in in_vals):
                        continue
                    out.append(subj)
                return _FakeExec(out)
            if "FROM pages" in sql:
                doc_val = next((v for v in params.values() if v in docs_by_id), None)
                if doc_val:
                    return _FakeExec(docs_by_id[doc_val].pages)
            return _FakeExec([])

        def execute(self, stmt):
            sql = str(stmt)
            if "FROM documents" in sql:
                if "is_published IS true" in sql:
                    return _FakeExec([(sem5_id, 1), (sem1_id, 1)])
                return _FakeExec([(sem5_id, 2), (sem1_id, 1)])
            if "FROM course_units" in sql:
                return _FakeExec([(sem5_id, 1), (sem1_id, 1)])
            return _FakeExec([])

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

    # Intentionally return BOTH Sem 5 and Sem 1 candidates from store to test defense-in-depth
    c5 = SearchCandidate(
        candidate_key="chunk:s5",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=Citation(
            subject_id=sem5_id,
            subject_code="CSET245",
            subject_name="Image Segmentation",
            document_id=doc5_pub_id,
            document_title="Sem5 Published Slides",
            doc_type="slides",
            page_id=p5_pub_id,
            page_number=1,
            slide_title="U-Net Architecture",
        ),
        snippet="U-Net uses skip connections",
        scoring_text="U-Net uses skip connections",
        dense_score=0.85,
    )
    c1 = SearchCandidate(
        candidate_key="chunk:s1",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=Citation(
            subject_id=sem1_id,
            subject_code="CS101",
            subject_name="Intro Programming",
            document_id=doc1_id,
            document_title="Sem1 Intro Slides",
            doc_type="slides",
            page_id=p1_id,
            page_number=1,
            slide_title="While Loops",
        ),
        snippet="While loops repeat",
        scoring_text="While loops repeat",
        dense_score=0.88,
    )

    class _LeakyStore:
        def fetch_material_candidates(self, *_a, **_kw):
            return [c5, c1], [c1, c5]

        def fetch_visual_candidates(self, *_a, **_kw):
            return [c5, c1], [c5, c1]

    sem5_scope = AccessScope.student(
        user_id=uuid.uuid4(),
        university="UniA",
        program="CSE",
        semester=5,
        allowed_subject_ids={sem5_id},
    )
    handler = AcademicToolHandler(
        session_provider=_session_provider,
        storage=storage,
        retrieval_service=RetrievalService(
            embedding_provider=_StubEmbedder(),
            reranker_provider=NoOpRerankerProvider(),
            candidate_store=_LeakyStore(),
        ),
        scope_resolver=lambda: sem5_scope,
    )
    return (
        handler,
        sem5_id,
        sem1_id,
        doc5_pub_id,
        doc5_draft_id,
        doc1_id,
        p5_pub_id,
        p5_draft_id,
        p1_id,
        a1_id,
    )


def test_sem5_student_cannot_discover_search_or_idor_sem1_or_drafts(tmp_path: Path) -> None:
    (
        handler,
        _sem5_id,
        _sem1_id,
        doc5_pub_id,
        doc5_draft_id,
        doc1_id,
        p5_pub_id,
        p5_draft_id,
        p1_id,
        a1_id,
    ) = _build_multi_semester_handler(tmp_path)

    # 1. list_subjects exposes only Sem 5 and only published document count (1, not 2)
    subjects_res = handler.list_subjects()
    assert len(subjects_res["subjects"]) == 1
    assert subjects_res["subjects"][0]["code"] == "CSET245"
    assert subjects_res["subjects"][0]["document_count"] == 1

    # 2. get_course_outline hides unpublished drafts and blocks Sem 1
    outline_5 = handler.get_course_outline(subject="CSET245")
    assert len(outline_5["units"][0]["documents"]) == 1
    assert outline_5["units"][0]["documents"][0]["title"] == "Sem5 Published Slides"

    with pytest.raises(AccessDeniedError):
        handler.get_course_outline(subject="CS101")

    # 3. Search post-filtering strips Sem 1 even if store returned it, and blocks explicit CS101
    search_res = handler.search_course_materials(query="loops or U-Net")
    assert all(h["citation"]["subject_code"] == "CSET245" for h in search_res["hits"])
    assert search_res["status"] == "ok"  # no fake ambiguity with CS101

    with pytest.raises(AccessDeniedError):
        handler.search_course_materials(query="loops", subject="CS101")

    # 4. Direct UUID IDOR attempts on Sem 1 & unpublished Sem 5 drafts are blocked
    with pytest.raises(AccessDeniedError):
        handler.get_slide_content(document_id=str(doc1_id), page_number=1)

    with pytest.raises(AccessDeniedError):
        handler.get_slide_content(document_id=str(doc5_draft_id), page_number=1)

    with pytest.raises(AccessDeniedError):
        handler.get_related_slides(page_id=str(p1_id))

    with pytest.raises(AccessDeniedError):
        handler.get_slide_image(page_id=str(p1_id))

    with pytest.raises(AccessDeniedError):
        handler.get_slide_image(asset_id=str(a1_id))

    with pytest.raises(AccessDeniedError):
        handler.get_slide_image(page_id=str(p5_draft_id))

    # 5. Authorized Sem 5 published slide works cleanly
    ok_content = handler.get_slide_content(document_id=str(doc5_pub_id), page_number=1)
    assert ok_content["pages"][0]["slide_title"] == "U-Net Architecture"
    _meta, img_bytes, mime = handler.get_slide_image(page_id=str(p5_pub_id))
    assert mime == "image/png"
    assert img_bytes.startswith(b"\x89PNG")
