"""Selective multimodal Vision enrichment for extracted and stored documents."""

import logging
import uuid

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.db.models import Document, VisualAsset
from acadmess.ingestion.models import ExtractedAsset, ExtractedDocument, ExtractedPage
from acadmess.providers.vision import VisionAnalysis, VisionProvider
from acadmess.storage.base import StorageBackend

logger = logging.getLogger(__name__)


class EnrichResult(BaseModel):
    """Summary returned from enriching an already-ingested document."""

    document_id: uuid.UUID
    active: bool
    enriched_assets: int = 0
    created_slide_assets: int = 0


def _format_description(analysis: VisionAnalysis) -> str:
    desc = analysis.description.strip()
    if analysis.searchable_terms:
        terms = ", ".join(t.strip() for t in analysis.searchable_terms if t.strip())
        if terms:
            return f"{desc}\nKeywords: {terms}"
    return desc


def _image_mime_for_ext(ext: str) -> str:
    clean = ext.lower().lstrip(".")
    if clean in {"jpg", "jpeg"}:
        return "image/jpeg"
    if clean == "webp":
        return "image/webp"
    return "image/png"


class VisionEnricher:
    """Enriches diagram, chart, and equation assets when a VisionProvider is active."""

    def __init__(
        self,
        vision_provider: VisionProvider,
        *,
        max_assets_per_doc: int = 50,
    ) -> None:
        self.vision_provider = vision_provider
        self.max_assets_per_doc = max_assets_per_doc

    @staticmethod
    def should_enrich_page(page: ExtractedPage) -> bool:
        """Return True if the page contains visuals, equations, or high layout complexity."""
        return page.has_visuals or page.has_equations or page.visual_complexity == "high"

    def enrich_document(self, extracted: ExtractedDocument) -> int:
        """Mutate ``extracted`` in place with Vision LLM analyses when active."""
        if not self.vision_provider.is_active:
            return 0

        calls = 0
        for page in extracted.pages:
            context = page.slide_title or page.raw_text[:400] or None

            for asset in page.assets:
                if calls >= self.max_assets_per_doc:
                    logger.info("Reached max_assets_per_doc=%d; stopping vision enrichment.", calls)
                    return calls
                analysis = self.vision_provider.analyze_image(
                    asset.image_bytes,
                    mime_type=_image_mime_for_ext(asset.image_ext),
                    context_text=context,
                )
                calls += 1
                if analysis is not None:
                    self._apply_analysis_to_extracted_asset(asset, analysis)

            if (
                calls < self.max_assets_per_doc
                and self.should_enrich_page(page)
                and not page.assets
                and page.rendered_image_bytes is not None
            ):
                analysis = self.vision_provider.analyze_image(
                    page.rendered_image_bytes,
                    mime_type=_image_mime_for_ext(page.rendered_image_ext),
                    context_text=context,
                )
                calls += 1
                if analysis is not None:
                    page.assets.append(
                        ExtractedAsset(
                            asset_index=0,
                            asset_type=analysis.asset_type,
                            title=analysis.title or page.slide_title,
                            description=_format_description(analysis),
                            extracted_latex=analysis.extracted_latex,
                            image_bytes=page.rendered_image_bytes,
                            image_ext=page.rendered_image_ext,
                            confidence=analysis.confidence,
                        )
                    )
                    if analysis.extracted_latex:
                        page.has_equations = True
                    page.has_visuals = True

        return calls

    def enrich_stored_document(
        self,
        session: Session,
        storage: StorageBackend,
        document_id: uuid.UUID,
        *,
        force: bool = False,
    ) -> EnrichResult:
        """Run Vision enrichment on an already-ingested Document in PostgreSQL."""
        if not self.vision_provider.is_active:
            return EnrichResult(document_id=document_id, active=False)

        doc = session.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise ValueError(f"Document {document_id} not found.")

        enriched = 0
        created = 0
        calls = 0

        for page in doc.pages:
            context = page.slide_title or page.raw_text[:400] or None

            for asset_row in page.visual_assets:
                if calls >= self.max_assets_per_doc:
                    break
                if not force and asset_row.confidence != "unverified" and asset_row.description:
                    continue
                img_bytes = storage.read_bytes(asset_row.image_storage_key)
                ext = asset_row.image_storage_key.rsplit(".", 1)[-1]
                analysis = self.vision_provider.analyze_image(
                    img_bytes,
                    mime_type=_image_mime_for_ext(ext),
                    context_text=context,
                )
                calls += 1
                if analysis is not None:
                    asset_row.asset_type = analysis.asset_type
                    asset_row.title = analysis.title or asset_row.title
                    asset_row.description = _format_description(analysis)
                    asset_row.extracted_latex = analysis.extracted_latex
                    asset_row.confidence = analysis.confidence
                    enriched += 1

            needs_slide_asset = (
                (page.has_visuals or page.has_equations or page.visual_complexity == "high")
                and not page.visual_assets
                and page.rendered_image_key is not None
            )
            if needs_slide_asset and calls < self.max_assets_per_doc and page.rendered_image_key:
                img_bytes = storage.read_bytes(page.rendered_image_key)
                ext = page.rendered_image_key.rsplit(".", 1)[-1]
                analysis = self.vision_provider.analyze_image(
                    img_bytes,
                    mime_type=_image_mime_for_ext(ext),
                    context_text=context,
                )
                calls += 1
                if analysis is not None:
                    session.add(
                        VisualAsset(
                            page_id=page.id,
                            document_id=doc.id,
                            subject_id=doc.subject_id,
                            asset_index=0,
                            asset_type=analysis.asset_type,
                            title=analysis.title or page.slide_title,
                            description=_format_description(analysis),
                            extracted_latex=analysis.extracted_latex,
                            image_storage_key=page.rendered_image_key,
                            confidence=analysis.confidence,
                        )
                    )
                    if analysis.extracted_latex:
                        page.has_equations = True
                    created += 1

        session.flush()
        return EnrichResult(
            document_id=doc.id,
            active=True,
            enriched_assets=enriched,
            created_slide_assets=created,
        )

    @staticmethod
    def _apply_analysis_to_extracted_asset(
        asset: ExtractedAsset, analysis: VisionAnalysis
    ) -> None:
        asset.asset_type = analysis.asset_type
        asset.title = analysis.title or asset.title
        asset.description = _format_description(analysis)
        if analysis.extracted_latex:
            asset.extracted_latex = analysis.extracted_latex
        asset.confidence = analysis.confidence
