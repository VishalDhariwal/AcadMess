"""Course-aware hybrid retrieval service (pgvector + FTS + pg_trgm + RRF + rerank)."""

import uuid
from collections import defaultdict
from typing import Any, Protocol

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from acadmess.auth.policy import AccessDeniedError
from acadmess.auth.scope import AccessScope
from acadmess.db.models import (
    Chunk,
    CourseUnit,
    Document,
    Page,
    StructuredTable,
    Subject,
    VisualAsset,
)
from acadmess.providers.embeddings import EmbeddingProvider
from acadmess.providers.rerankers import NoOpRerankerProvider, RerankerProvider
from acadmess.retrieval.models import (
    Citation,
    RetrievedHit,
    SearchCandidate,
    SearchResponse,
)
from acadmess.retrieval.scoring import (
    classify_evidence_strength,
    detect_subject_ambiguity,
    reciprocal_rank_fusion,
)


class CandidateStore(Protocol):
    """Abstraction over dense and lexical candidate retrieval."""

    def fetch_material_candidates(
        self,
        session: Session,
        *,
        query: str,
        query_vector: list[float],
        subject_id: uuid.UUID | None = None,
        allowed_subject_ids: frozenset[uuid.UUID] | None = None,
        include_unpublished: bool = True,
        unit_order: int | None = None,
        doc_type: str | None = None,
        chunk_types: list[str] | None = None,
        top_k: int = 40,
    ) -> tuple[list[SearchCandidate], list[SearchCandidate]]: ...

    def fetch_visual_candidates(
        self,
        session: Session,
        *,
        query: str,
        query_vector: list[float],
        subject_id: uuid.UUID | None = None,
        allowed_subject_ids: frozenset[uuid.UUID] | None = None,
        include_unpublished: bool = True,
        asset_types: list[str] | None = None,
        top_k: int = 40,
    ) -> tuple[list[SearchCandidate], list[SearchCandidate]]: ...


def _build_citation(
    subj: Subject,
    unit: CourseUnit | None,
    doc: Document,
    page: Page,
) -> Citation:
    return Citation(
        subject_id=subj.id,
        subject_code=subj.code,
        subject_name=subj.name,
        unit_order=unit.unit_order if unit else None,
        unit_title=unit.title if unit else None,
        document_id=doc.id,
        document_title=doc.title,
        doc_type=doc.doc_type,
        doc_order=doc.doc_order,
        page_id=page.id,
        page_number=page.page_number,
        slide_title=page.slide_title,
    )


class PostgresCandidateStore:
    """Executes pgvector cosine, PostgreSQL FTS, and pg_trgm queries."""

    def fetch_material_candidates(
        self,
        session: Session,
        *,
        query: str,
        query_vector: list[float],
        subject_id: uuid.UUID | None = None,
        allowed_subject_ids: frozenset[uuid.UUID] | None = None,
        include_unpublished: bool = True,
        unit_order: int | None = None,
        doc_type: str | None = None,
        chunk_types: list[str] | None = None,
        top_k: int = 40,
    ) -> tuple[list[SearchCandidate], list[SearchCandidate]]:
        dense_chunks = self._dense_chunks(
            session,
            query_vector=query_vector,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=unit_order,
            doc_type=doc_type,
            chunk_types=chunk_types,
            top_k=top_k,
        )
        lex_chunks = self._lexical_chunks(
            session,
            query=query,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=unit_order,
            doc_type=doc_type,
            chunk_types=chunk_types,
            top_k=top_k,
        )

        include_tables = not chunk_types or "table" in chunk_types
        if include_tables:
            dense_tables = self._dense_tables(
                session,
                query_vector=query_vector,
                subject_id=subject_id,
                allowed_subject_ids=allowed_subject_ids,
                include_unpublished=include_unpublished,
                unit_order=unit_order,
                doc_type=doc_type,
                top_k=max(10, top_k // 2),
            )
            lex_tables = self._lexical_tables(
                session,
                query=query,
                subject_id=subject_id,
                allowed_subject_ids=allowed_subject_ids,
                include_unpublished=include_unpublished,
                unit_order=unit_order,
                doc_type=doc_type,
                top_k=max(10, top_k // 2),
            )
            dense_chunks.extend(dense_tables)
            lex_chunks.extend(lex_tables)
            dense_chunks.sort(key=lambda c: c.dense_score or 0.0, reverse=True)
            lex_chunks.sort(key=lambda c: c.lexical_score or 0.0, reverse=True)

        self._hydrate_page_asset_ids(session, dense_chunks + lex_chunks)
        return dense_chunks[:top_k], lex_chunks[:top_k]

    def fetch_visual_candidates(
        self,
        session: Session,
        *,
        query: str,
        query_vector: list[float],
        subject_id: uuid.UUID | None = None,
        allowed_subject_ids: frozenset[uuid.UUID] | None = None,
        include_unpublished: bool = True,
        asset_types: list[str] | None = None,
        top_k: int = 40,
    ) -> tuple[list[SearchCandidate], list[SearchCandidate]]:
        dense_assets = self._dense_visuals(
            session,
            query_vector=query_vector,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            asset_types=asset_types,
            top_k=top_k,
        )
        lex_assets = self._lexical_visuals(
            session,
            query=query,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            asset_types=asset_types,
            top_k=top_k,
        )
        return dense_assets, lex_assets

    @staticmethod
    def _apply_material_filters(
        stmt: Any,
        *,
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        unit_order: int | None,
        doc_type: str | None,
    ) -> Any:
        if subject_id is not None:
            stmt = stmt.where(Document.subject_id == subject_id)
        if allowed_subject_ids is not None:
            stmt = stmt.where(Document.subject_id.in_(allowed_subject_ids))
        if not include_unpublished:
            stmt = stmt.where(Document.is_published.is_(True))
        if unit_order is not None:
            stmt = stmt.where(CourseUnit.unit_order == unit_order)
        if doc_type is not None:
            stmt = stmt.where(Document.doc_type == doc_type)
        return stmt

    def _dense_chunks(
        self,
        session: Session,
        *,
        query_vector: list[float],
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        unit_order: int | None,
        doc_type: str | None,
        chunk_types: list[str] | None,
        top_k: int,
    ) -> list[SearchCandidate]:
        dist = Chunk.embedding.cosine_distance(query_vector)
        sim_expr = (1.0 - dist).label("dense_score")
        stmt = (
            select(Chunk, Page, Document, Subject, CourseUnit, sim_expr)
            .join(Page, Chunk.page_id == Page.id)
            .join(Document, Chunk.document_id == Document.id)
            .join(Subject, Chunk.subject_id == Subject.id)
            .outerjoin(CourseUnit, Document.unit_id == CourseUnit.id)
            .where(Chunk.embedding.is_not(None))
            .where(Document.ingestion_status == "ready")
        )
        stmt = self._apply_material_filters(
            stmt,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=unit_order,
            doc_type=doc_type,
        )
        if chunk_types:
            stmt = stmt.where(Chunk.chunk_type.in_(chunk_types))
        stmt = stmt.order_by(dist.asc()).limit(top_k)

        rows = session.execute(stmt).all()
        return [
            SearchCandidate(
                candidate_key=f"chunk:{chunk.id}",
                source_kind="chunk",
                item_id=chunk.id,
                citation=_build_citation(subj, unit, doc, page),
                snippet=chunk.content,
                scoring_text=chunk.contextual_text,
                chunk_type=chunk.chunk_type,
                dense_score=float(score),
                has_visuals=page.has_visuals,
                has_tables=page.has_tables,
                has_equations=page.has_equations,
                rendered_image_key=page.rendered_image_key,
            )
            for chunk, page, doc, subj, unit, score in rows
        ]

    def _lexical_chunks(
        self,
        session: Session,
        *,
        query: str,
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        unit_order: int | None,
        doc_type: str | None,
        chunk_types: list[str] | None,
        top_k: int,
    ) -> list[SearchCandidate]:
        ts_query = func.websearch_to_tsquery("english", query)
        fts_rank = func.ts_rank_cd(Chunk.tsv, ts_query)
        trgm_sim = func.similarity(Chunk.content, query)
        lex_expr = (fts_rank + trgm_sim * 0.5).label("lexical_score")

        stmt = (
            select(Chunk, Page, Document, Subject, CourseUnit, lex_expr)
            .join(Page, Chunk.page_id == Page.id)
            .join(Document, Chunk.document_id == Document.id)
            .join(Subject, Chunk.subject_id == Subject.id)
            .outerjoin(CourseUnit, Document.unit_id == CourseUnit.id)
            .where(Document.ingestion_status == "ready")
            .where(or_(Chunk.tsv.op("@@")(ts_query), trgm_sim >= 0.12))
        )
        stmt = self._apply_material_filters(
            stmt,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=unit_order,
            doc_type=doc_type,
        )
        if chunk_types:
            stmt = stmt.where(Chunk.chunk_type.in_(chunk_types))
        stmt = stmt.order_by(lex_expr.desc()).limit(top_k)

        rows = session.execute(stmt).all()
        return [
            SearchCandidate(
                candidate_key=f"chunk:{chunk.id}",
                source_kind="chunk",
                item_id=chunk.id,
                citation=_build_citation(subj, unit, doc, page),
                snippet=chunk.content,
                scoring_text=chunk.contextual_text,
                chunk_type=chunk.chunk_type,
                lexical_score=float(score),
                has_visuals=page.has_visuals,
                has_tables=page.has_tables,
                has_equations=page.has_equations,
                rendered_image_key=page.rendered_image_key,
            )
            for chunk, page, doc, subj, unit, score in rows
        ]

    def _dense_tables(
        self,
        session: Session,
        *,
        query_vector: list[float],
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        unit_order: int | None,
        doc_type: str | None,
        top_k: int,
    ) -> list[SearchCandidate]:
        dist = StructuredTable.embedding.cosine_distance(query_vector)
        sim_expr = (1.0 - dist).label("dense_score")
        stmt = (
            select(StructuredTable, Page, Document, Subject, CourseUnit, sim_expr)
            .join(Page, StructuredTable.page_id == Page.id)
            .join(Document, StructuredTable.document_id == Document.id)
            .join(Subject, StructuredTable.subject_id == Subject.id)
            .outerjoin(CourseUnit, Document.unit_id == CourseUnit.id)
            .where(StructuredTable.embedding.is_not(None))
            .where(Document.ingestion_status == "ready")
        )
        stmt = self._apply_material_filters(
            stmt,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=unit_order,
            doc_type=doc_type,
        )
        stmt = stmt.order_by(dist.asc()).limit(top_k)
        rows = session.execute(stmt).all()
        return [
            SearchCandidate(
                candidate_key=f"table:{tbl.id}",
                source_kind="table",
                item_id=tbl.id,
                citation=_build_citation(subj, unit, doc, page),
                snippet=tbl.markdown_table or tbl.summary_text,
                scoring_text=f"{tbl.caption or ''} {tbl.summary_text}\n{tbl.markdown_table}",
                chunk_type="table",
                dense_score=float(score),
                has_visuals=page.has_visuals,
                has_tables=True,
                has_equations=page.has_equations,
                rendered_image_key=page.rendered_image_key,
            )
            for tbl, page, doc, subj, unit, score in rows
        ]

    def _lexical_tables(
        self,
        session: Session,
        *,
        query: str,
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        unit_order: int | None,
        doc_type: str | None,
        top_k: int,
    ) -> list[SearchCandidate]:
        ts_query = func.websearch_to_tsquery("english", query)
        fts_rank = func.ts_rank_cd(StructuredTable.tsv, ts_query)
        trgm_sim = func.similarity(StructuredTable.markdown_table, query)
        lex_expr = (fts_rank + trgm_sim * 0.5).label("lexical_score")
        stmt = (
            select(StructuredTable, Page, Document, Subject, CourseUnit, lex_expr)
            .join(Page, StructuredTable.page_id == Page.id)
            .join(Document, StructuredTable.document_id == Document.id)
            .join(Subject, StructuredTable.subject_id == Subject.id)
            .outerjoin(CourseUnit, Document.unit_id == CourseUnit.id)
            .where(Document.ingestion_status == "ready")
            .where(or_(StructuredTable.tsv.op("@@")(ts_query), trgm_sim >= 0.12))
        )
        stmt = self._apply_material_filters(
            stmt,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=unit_order,
            doc_type=doc_type,
        )
        stmt = stmt.order_by(lex_expr.desc()).limit(top_k)
        rows = session.execute(stmt).all()
        return [
            SearchCandidate(
                candidate_key=f"table:{tbl.id}",
                source_kind="table",
                item_id=tbl.id,
                citation=_build_citation(subj, unit, doc, page),
                snippet=tbl.markdown_table or tbl.summary_text,
                scoring_text=f"{tbl.caption or ''} {tbl.summary_text}\n{tbl.markdown_table}",
                chunk_type="table",
                lexical_score=float(score),
                has_visuals=page.has_visuals,
                has_tables=True,
                has_equations=page.has_equations,
                rendered_image_key=page.rendered_image_key,
            )
            for tbl, page, doc, subj, unit, score in rows
        ]

    def _dense_visuals(
        self,
        session: Session,
        *,
        query_vector: list[float],
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        asset_types: list[str] | None,
        top_k: int,
    ) -> list[SearchCandidate]:
        dist = VisualAsset.embedding.cosine_distance(query_vector)
        sim_expr = (1.0 - dist).label("dense_score")
        stmt = (
            select(VisualAsset, Page, Document, Subject, CourseUnit, sim_expr)
            .join(Page, VisualAsset.page_id == Page.id)
            .join(Document, VisualAsset.document_id == Document.id)
            .join(Subject, VisualAsset.subject_id == Subject.id)
            .outerjoin(CourseUnit, Document.unit_id == CourseUnit.id)
            .where(VisualAsset.embedding.is_not(None))
            .where(Document.ingestion_status == "ready")
        )
        stmt = self._apply_material_filters(
            stmt,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=None,
            doc_type=None,
        )
        if asset_types:
            stmt = stmt.where(VisualAsset.asset_type.in_(asset_types))
        stmt = stmt.order_by(dist.asc()).limit(top_k)
        rows = session.execute(stmt).all()
        return [
            self._visual_candidate(asset, page, doc, subj, unit, dense_score=float(score))
            for asset, page, doc, subj, unit, score in rows
        ]

    def _lexical_visuals(
        self,
        session: Session,
        *,
        query: str,
        subject_id: uuid.UUID | None,
        allowed_subject_ids: frozenset[uuid.UUID] | None,
        include_unpublished: bool,
        asset_types: list[str] | None,
        top_k: int,
    ) -> list[SearchCandidate]:
        ts_query = func.websearch_to_tsquery("english", query)
        asset_fts = func.ts_rank_cd(VisualAsset.tsv, ts_query)
        asset_trgm = func.similarity(VisualAsset.description, query)
        # Fallback to surrounding slide title/text when Vision LLM is inactive in .env
        page_text_expr = func.coalesce(Page.slide_title, "") + " " + Page.raw_text
        page_trgm = func.similarity(page_text_expr, query)
        page_fts = func.ts_rank_cd(func.to_tsvector("english", page_text_expr), ts_query)
        lex_expr = (asset_fts + asset_trgm * 0.5 + page_fts * 0.6 + page_trgm * 0.3).label(
            "lexical_score"
        )

        stmt = (
            select(VisualAsset, Page, Document, Subject, CourseUnit, lex_expr)
            .join(Page, VisualAsset.page_id == Page.id)
            .join(Document, VisualAsset.document_id == Document.id)
            .join(Subject, VisualAsset.subject_id == Subject.id)
            .outerjoin(CourseUnit, Document.unit_id == CourseUnit.id)
            .where(Document.ingestion_status == "ready")
            .where(
                or_(
                    VisualAsset.tsv.op("@@")(ts_query),
                    asset_trgm >= 0.12,
                    func.to_tsvector("english", page_text_expr).op("@@")(ts_query),
                    page_trgm >= 0.12,
                )
            )
        )
        stmt = self._apply_material_filters(
            stmt,
            subject_id=subject_id,
            allowed_subject_ids=allowed_subject_ids,
            include_unpublished=include_unpublished,
            unit_order=None,
            doc_type=None,
        )
        if asset_types:
            stmt = stmt.where(VisualAsset.asset_type.in_(asset_types))
        stmt = stmt.order_by(lex_expr.desc()).limit(top_k)
        rows = session.execute(stmt).all()
        return [
            self._visual_candidate(asset, page, doc, subj, unit, lexical_score=float(score))
            for asset, page, doc, subj, unit, score in rows
        ]

    @staticmethod
    def _visual_candidate(
        asset: VisualAsset,
        page: Page,
        doc: Document,
        subj: Subject,
        unit: CourseUnit | None,
        *,
        dense_score: float | None = None,
        lexical_score: float | None = None,
    ) -> SearchCandidate:
        snippet = asset.description or asset.title or page.slide_title or page.raw_text[:240]
        scoring_text = "\n".join(
            p
            for p in (
                asset.title or "",
                asset.description,
                asset.extracted_latex or "",
                page.slide_title or "",
                page.raw_text[:300],
            )
            if p
        )
        return SearchCandidate(
            candidate_key=f"asset:{asset.id}",
            source_kind="visual_asset",
            item_id=asset.id,
            citation=_build_citation(subj, unit, doc, page),
            snippet=snippet,
            scoring_text=scoring_text,
            chunk_type=asset.asset_type,
            dense_score=dense_score,
            lexical_score=lexical_score,
            has_visuals=True,
            has_tables=page.has_tables,
            has_equations=page.has_equations or asset.asset_type == "equation",
            rendered_image_key=asset.image_storage_key or page.rendered_image_key,
            asset_ids=[asset.id],
        )

    @staticmethod
    def _hydrate_page_asset_ids(
        session: Session, candidates: list[SearchCandidate]
    ) -> None:
        page_ids = list({c.citation.page_id for c in candidates})
        if not page_ids:
            return
        rows = session.execute(
            select(VisualAsset.page_id, VisualAsset.id).where(
                VisualAsset.page_id.in_(page_ids)
            )
        ).all()
        by_page: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        for pid, aid in rows:
            by_page[pid].append(aid)
        for cand in candidates:
            if not cand.asset_ids:
                cand.asset_ids = by_page.get(cand.citation.page_id, [])


class RetrievalService:
    """Orchestrates hybrid retrieval, RRF, ambiguity detection, reranking, and gating."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        *,
        reranker_provider: RerankerProvider | None = None,
        candidate_store: CandidateStore | None = None,
    ) -> None:
        self.embedding_provider = embedding_provider
        self.reranker_provider = reranker_provider or NoOpRerankerProvider()
        self.candidate_store = candidate_store or PostgresCandidateStore()

    def search_materials(
        self,
        session: Session,
        query: str,
        *,
        subject_code: str | None = None,
        subject_id: uuid.UUID | None = None,
        unit_order: int | None = None,
        doc_type: str | None = None,
        chunk_types: list[str] | None = None,
        limit: int = 8,
        scope: AccessScope | None = None,
    ) -> SearchResponse:
        if scope is not None and not scope.is_admin and not scope.allowed_subject_ids:
            return SearchResponse(
                query=query,
                status="no_results",
                evidence_strength="none",
                guidance="You are not enrolled in any active courses for this semester.",
            )

        resolved_subject_id = self._resolve_subject_id(
            session, subject_id=subject_id, subject_code=subject_code, scope=scope
        )
        allowed_ids = (
            None if (scope is None or scope.is_admin) else scope.allowed_subject_ids
        )
        include_unpub = scope is None or scope.include_unpublished

        query_vec = self.embedding_provider.embed_query(query)
        dense, lexical = self.candidate_store.fetch_material_candidates(
            session,
            query=query,
            query_vector=query_vec,
            subject_id=resolved_subject_id,
            allowed_subject_ids=allowed_ids,
            include_unpublished=include_unpub,
            unit_order=unit_order,
            doc_type=doc_type,
            chunk_types=chunk_types,
            top_k=40,
        )
        return self._rank_and_package(
            query=query,
            dense=dense,
            lexical=lexical,
            scoped_to_subject=resolved_subject_id is not None,
            limit=limit,
            scope=scope,
        )

    def search_visual_assets(
        self,
        session: Session,
        query: str,
        *,
        subject_code: str | None = None,
        subject_id: uuid.UUID | None = None,
        asset_types: list[str] | None = None,
        limit: int = 8,
        scope: AccessScope | None = None,
    ) -> SearchResponse:
        if scope is not None and not scope.is_admin and not scope.allowed_subject_ids:
            return SearchResponse(
                query=query,
                status="no_results",
                evidence_strength="none",
                guidance="You are not enrolled in any active courses for this semester.",
            )

        resolved_subject_id = self._resolve_subject_id(
            session, subject_id=subject_id, subject_code=subject_code, scope=scope
        )
        allowed_ids = (
            None if (scope is None or scope.is_admin) else scope.allowed_subject_ids
        )
        include_unpub = scope is None or scope.include_unpublished

        query_vec = self.embedding_provider.embed_query(query)
        dense, lexical = self.candidate_store.fetch_visual_candidates(
            session,
            query=query,
            query_vector=query_vec,
            subject_id=resolved_subject_id,
            allowed_subject_ids=allowed_ids,
            include_unpublished=include_unpub,
            asset_types=asset_types,
            top_k=40,
        )
        return self._rank_and_package(
            query=query,
            dense=dense,
            lexical=lexical,
            scoped_to_subject=resolved_subject_id is not None,
            limit=limit,
            dedup_by_page=False,
            scope=scope,
        )

    @staticmethod
    def _resolve_subject_id(
        session: Session,
        *,
        subject_id: uuid.UUID | None,
        subject_code: str | None,
        scope: AccessScope | None = None,
    ) -> uuid.UUID | None:
        if subject_id is not None:
            if scope is not None and not scope.allows_subject(subject_id):
                raise AccessDeniedError("Access denied to subject.")
            return subject_id
        if subject_code:
            stmt = select(Subject).where(Subject.code == subject_code.strip().upper())
            if scope is not None and scope.university:
                stmt = stmt.where(Subject.university == scope.university)
            if scope is not None and not scope.is_admin:
                if not scope.allowed_subject_ids:
                    raise AccessDeniedError("Subject not found or not enrolled.")
                stmt = stmt.where(Subject.id.in_(scope.allowed_subject_ids))
            matches = list(session.scalars(stmt).all())
            if not matches:
                if scope is not None and not scope.is_admin:
                    raise AccessDeniedError(
                        f"Subject {subject_code!r} is not in your enrolled courses."
                    )
                raise ValueError(f"Subject {subject_code!r} not found.")
            if len(matches) > 1:
                raise ValueError(
                    f"Multiple universities have subject {subject_code!r}; specify university."
                )
            return matches[0].id
        return None

    def _rank_and_package(
        self,
        *,
        query: str,
        dense: list[SearchCandidate],
        lexical: list[SearchCandidate],
        scoped_to_subject: bool,
        limit: int,
        dedup_by_page: bool = True,
        scope: AccessScope | None = None,
    ) -> SearchResponse:
        if scope is not None and not scope.is_admin:
            dense = [
                c
                for c in dense
                if scope.allows_subject(c.citation.subject_id)
                and scope.allows_document(c.citation.document_id)
            ]
            lexical = [
                c
                for c in lexical
                if scope.allows_subject(c.citation.subject_id)
                and scope.allows_document(c.citation.document_id)
            ]

        merged: dict[str, SearchCandidate] = {}
        for item in dense:
            merged[item.candidate_key] = item.model_copy()
        for item in lexical:
            if item.candidate_key in merged:
                existing = merged[item.candidate_key]
                existing.lexical_score = item.lexical_score
            else:
                merged[item.candidate_key] = item.model_copy()

        if not merged:
            return SearchResponse(
                query=query,
                status="no_results",
                evidence_strength="none",
                guidance="No matching course material was found for this query.",
            )

        rrf_scores = reciprocal_rank_fusion(
            [
                [(c.candidate_key, c.dense_score or 0.0) for c in dense],
                [(c.candidate_key, c.lexical_score or 0.0) for c in lexical],
            ],
            k=60,
        )
        for key, score in rrf_scores.items():
            merged[key].rrf_score = score

        ranked = sorted(merged.values(), key=lambda c: c.rrf_score, reverse=True)[:13]

        ambiguous: list[Any] = []
        if not scoped_to_subject:
            ambiguous = detect_subject_ambiguity(ranked[:12])

        reranker_active = self.reranker_provider.is_active
        if reranker_active and ranked:
            scores = self.reranker_provider.score_pairs(
                query, [c.scoring_text for c in ranked]
            )
            for cand, r_score in zip(ranked, scores, strict=True):
                cand.rerank_score = r_score
            ranked.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)

        hits: list[RetrievedHit] = []
        seen_pages: set[uuid.UUID] = set()
        for cand in ranked:
            if dedup_by_page and cand.citation.page_id in seen_pages:
                continue
            seen_pages.add(cand.citation.page_id)
            final_score = (
                cand.rerank_score
                if (reranker_active and cand.rerank_score is not None)
                else cand.rrf_score
            )
            hits.append(
                RetrievedHit(
                    hit_id=cand.item_id,
                    source_kind=cand.source_kind,
                    citation=cand.citation,
                    snippet=cand.snippet,
                    chunk_type=cand.chunk_type,
                    dense_score=cand.dense_score,
                    lexical_score=cand.lexical_score,
                    rrf_score=cand.rrf_score,
                    rerank_score=cand.rerank_score,
                    final_score=final_score,
                    has_visuals=cand.has_visuals,
                    has_tables=cand.has_tables,
                    has_equations=cand.has_equations,
                    rendered_image_key=cand.rendered_image_key,
                    asset_ids=cand.asset_ids,
                )
            )
            if len(hits) >= limit:
                break

        evidence = classify_evidence_strength(hits, reranker_active=reranker_active)
        if ambiguous:
            codes = ", ".join(f"{a.code} ({a.name})" for a in ambiguous)
            return SearchResponse(
                query=query,
                status="ambiguous_subject",
                evidence_strength=evidence,
                ambiguous_subjects=ambiguous,
                hits=hits,
                guidance=(
                    f"Matches span multiple courses ({codes}). "
                    "Clarify which subject the student wants before teaching."
                ),
            )

        guidance = None
        if evidence in {"low", "none"}:
            guidance = (
                "Course evidence is weak or absent. Inform the student clearly if their "
                "uploaded materials do not cover this topic before offering general knowledge."
            )

        return SearchResponse(
            query=query,
            status="ok",
            evidence_strength=evidence,
            hits=hits,
            guidance=guidance,
        )
