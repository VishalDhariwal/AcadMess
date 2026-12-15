"""Embedding indexer for chunks, structured tables, and visual asset descriptions."""

import uuid

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.db.models import Chunk, StructuredTable, Subject, VisualAsset
from acadmess.providers.embeddings import EmbeddingProvider


class IndexStats(BaseModel):
    """Counts of embedded rows updated during indexing or backfill."""

    chunks_embedded: int = 0
    tables_embedded: int = 0
    assets_embedded: int = 0


def _table_embedding_text(table: StructuredTable) -> str:
    parts = [p.strip() for p in (table.caption or "", table.summary_text) if p and p.strip()]
    return "\n".join(parts)


def _asset_embedding_text(asset: VisualAsset) -> str:
    parts = [
        p.strip()
        for p in (asset.title or "", asset.description, asset.extracted_latex or "")
        if p and p.strip()
    ]
    return "\n".join(parts)


class EmbeddingIndexer:
    """Computes and stores dense vector embeddings for academic content."""

    def __init__(self, embedding_provider: EmbeddingProvider) -> None:
        self.embedding_provider = embedding_provider

    def index_document(
        self,
        session: Session,
        document_id: uuid.UUID,
        *,
        force: bool = False,
    ) -> IndexStats:
        """Compute embeddings for all un-embedded rows of a single document."""
        return self._embed_scope(session, document_id=document_id, force=force)

    def backfill(
        self,
        session: Session,
        *,
        subject_code: str | None = None,
        force: bool = False,
    ) -> IndexStats:
        """Compute embeddings for all matching rows across the library."""
        subject_id: uuid.UUID | None = None
        if subject_code:
            subj = session.scalar(
                select(Subject).where(Subject.code == subject_code.strip().upper())
            )
            if subj is None:
                raise ValueError(f"Subject {subject_code!r} not found.")
            subject_id = subj.id
        return self._embed_scope(session, subject_id=subject_id, force=force)

    def _embed_scope(
        self,
        session: Session,
        *,
        subject_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        force: bool = False,
    ) -> IndexStats:
        chunk_stmt = select(Chunk)
        table_stmt = select(StructuredTable)
        asset_stmt = select(VisualAsset)

        if subject_id is not None:
            chunk_stmt = chunk_stmt.where(Chunk.subject_id == subject_id)
            table_stmt = table_stmt.where(StructuredTable.subject_id == subject_id)
            asset_stmt = asset_stmt.where(VisualAsset.subject_id == subject_id)

        if document_id is not None:
            chunk_stmt = chunk_stmt.where(Chunk.document_id == document_id)
            table_stmt = table_stmt.where(StructuredTable.document_id == document_id)
            asset_stmt = asset_stmt.where(VisualAsset.document_id == document_id)

        if not force:
            chunk_stmt = chunk_stmt.where(Chunk.embedding.is_(None))
            table_stmt = table_stmt.where(StructuredTable.embedding.is_(None))
            asset_stmt = asset_stmt.where(VisualAsset.embedding.is_(None))

        chunks = list(session.scalars(chunk_stmt).all())
        tables = list(session.scalars(table_stmt).all())
        assets = [a for a in session.scalars(asset_stmt).all() if _asset_embedding_text(a)]

        if chunks:
            vecs = self.embedding_provider.embed_documents([c.contextual_text for c in chunks])
            for row, vec in zip(chunks, vecs, strict=True):
                row.embedding = vec

        if tables:
            tbl_texts = [_table_embedding_text(t) or t.markdown_table for t in tables]
            vecs = self.embedding_provider.embed_documents(tbl_texts)
            for row, vec in zip(tables, vecs, strict=True):
                row.embedding = vec

        if assets:
            vecs = self.embedding_provider.embed_documents(
                [_asset_embedding_text(a) for a in assets]
            )
            for row, vec in zip(assets, vecs, strict=True):
                row.embedding = vec

        session.flush()
        return IndexStats(
            chunks_embedded=len(chunks),
            tables_embedded=len(tables),
            assets_embedded=len(assets),
        )
