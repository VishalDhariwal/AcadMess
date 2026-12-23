"""Lightweight, no-RAG ingestion service for Quick Upload documents."""

import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from acadmess.config import Settings, get_settings
from acadmess.db.models import QuickDocument, QuickPage
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.formatting import strip_nul_bytes
from acadmess.ingestion.image_parser import IMAGE_EXTENSIONS, ImageParser
from acadmess.ingestion.ipynb_parser import IpynbParser
from acadmess.ingestion.models import ExtractedDocument
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.ingestion.renderer import LibreOfficeRenderer
from acadmess.ingestion.vision_enricher import VisionEnricher
from acadmess.providers.vision import build_vision_provider
from acadmess.storage.base import (
    StorageBackend,
    quick_asset_image_key,
    quick_document_source_key,
    quick_page_image_key,
)
from acadmess.storage.factory import build_storage_backend


class QuickIngestionService:
    """Parses standalone files directly into QuickDocument/QuickPage with zero embeddings."""

    def __init__(
        self,
        storage: StorageBackend,
        *,
        pdf_parser: PdfParser,
        pptx_parser: PptxParser,
        docx_parser: DocxParser,
        ipynb_parser: IpynbParser,
        image_parser: ImageParser,
        vision_enricher: VisionEnricher | None = None,
    ) -> None:
        self.storage = storage
        self.pdf_parser = pdf_parser
        self.pptx_parser = pptx_parser
        self.docx_parser = docx_parser
        self.ipynb_parser = ipynb_parser
        self.image_parser = image_parser
        self.vision_enricher = vision_enricher

    def process_file(
        self,
        session: Session,
        file_path: Path,
        *,
        doc_id: uuid.UUID | None = None,
        source_filename: str,
        file_hash: str,
        file_size: int,
        title: str | None = None,
        workspace_id: uuid.UUID | None = None,
        uploaded_by_user_id: uuid.UUID | None = None,
        is_published: bool = True,
        parse_images: bool = True,
        deep_extraction: bool = False,
        include_outputs: bool = True,
    ) -> QuickDocument:
        ext = Path(source_filename).suffix.lower()
        ws_key = str(workspace_id) if workspace_id is not None else None

        qdoc_id = doc_id or uuid.uuid4()
        clean_title = (title or "").strip() or Path(source_filename).stem
        src_key = quick_document_source_key(str(qdoc_id), source_filename, workspace_id=ws_key)
        self.storage.save_file(src_key, file_path)

        qdoc = session.get(QuickDocument, qdoc_id)
        if qdoc is None:
            qdoc = QuickDocument(
                id=qdoc_id,
                workspace_id=workspace_id,
                uploaded_by_user_id=uploaded_by_user_id,
                title=clean_title,
                source_filename=source_filename,
                source_mime_type="application/octet-stream",
                file_ext=ext,
                file_sha256=file_hash,
                file_size_bytes=file_size,
                source_storage_key=src_key,
                total_pages=0,
                ingestion_status="processing",
                is_published=is_published,
            )
            session.add(qdoc)
            session.flush()
        else:
            qdoc.ingestion_status = "processing"
            qdoc.error_message = None
            qdoc.pages.clear()
            session.flush()

        try:
            extracted = self._dispatch_parse(
                ext,
                file_path,
                title=clean_title,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
                include_outputs=include_outputs,
            )
            if parse_images and self.vision_enricher is not None:
                self.vision_enricher.enrich_document(extracted)

            qdoc.source_mime_type = extracted.source_mime_type
            qdoc.total_pages = len(extracted.pages)
            qdoc.metadata_json = extracted.metadata_json

            for ext_page in extracted.pages:
                rendered_key: str | None = None
                if ext_page.rendered_image_bytes is not None:
                    rendered_key = quick_page_image_key(
                        str(qdoc.id),
                        ext_page.page_number,
                        ext_page.rendered_image_ext,
                        workspace_id=ws_key,
                    )
                    self.storage.save_bytes(rendered_key, ext_page.rendered_image_bytes)

                md_parts = [strip_nul_bytes(ext_page.clean_markdown) or ""]
                for tbl in ext_page.tables:
                    if tbl.markdown_table:
                        md_parts.append(strip_nul_bytes(tbl.markdown_table) or "")
                saved_assets: list[dict[str, object]] = []
                for asset in ext_page.assets:
                    a_key = quick_asset_image_key(
                        str(qdoc.id),
                        ext_page.page_number,
                        asset.asset_index,
                        asset.image_ext,
                        workspace_id=ws_key,
                    )
                    self.storage.save_bytes(a_key, asset.image_bytes)
                    saved_assets.append(
                        {
                            "asset_index": asset.asset_index,
                            "asset_type": asset.asset_type,
                            "title": strip_nul_bytes(asset.title),
                            "image_key": a_key,
                        }
                    )
                    if asset.description and asset.description not in md_parts[0]:
                        md_parts.append(f"*[Visual: {strip_nul_bytes(asset.description)}]*")
                    if asset.extracted_latex:
                        md_parts.append(f"$$\n{strip_nul_bytes(asset.extracted_latex)}\n$$")

                page_meta = dict(ext_page.metadata_json or {})
                if saved_assets:
                    page_meta["assets"] = saved_assets

                session.add(
                    QuickPage(
                        quick_document_id=qdoc.id,
                        page_number=ext_page.page_number,
                        label=strip_nul_bytes(ext_page.slide_title),
                        raw_text=strip_nul_bytes(ext_page.raw_text) or "",
                        clean_markdown="\n\n".join(p for p in md_parts if p).strip(),
                        rendered_image_key=rendered_key,
                        has_visuals=ext_page.has_visuals or bool(saved_assets),
                        has_tables=ext_page.has_tables,
                        has_equations=ext_page.has_equations,
                        metadata_json=page_meta,
                    )
                )

            qdoc.ingestion_status = "ready"
            session.flush()
            return qdoc
        except Exception as exc:
            session.rollback()
            existing = session.get(QuickDocument, qdoc_id)
            if existing is not None:
                existing.ingestion_status = "failed"
                existing.error_message = str(exc)
                session.flush()
            raise

    def _dispatch_parse(
        self,
        ext: str,
        file_path: Path,
        *,
        title: str,
        parse_images: bool,
        deep_extraction: bool,
        include_outputs: bool,
    ) -> ExtractedDocument:
        if ext == ".pdf":
            return self.pdf_parser.parse(
                file_path,
                title=title,
                render_pages=parse_images,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
            )
        if ext == ".pptx":
            return self.pptx_parser.parse(
                file_path,
                title=title,
                render_slides=parse_images,
                parse_images=parse_images,
            )
        if ext == ".docx":
            return self.docx_parser.parse(
                file_path,
                title=title,
                render_pages=parse_images,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
            )
        if ext == ".ipynb":
            return self.ipynb_parser.parse(
                file_path,
                title=title,
                parse_images=parse_images,
                include_outputs=include_outputs,
            )
        if ext in IMAGE_EXTENSIONS:
            return self.image_parser.parse(
                file_path,
                title=title,
                parse_images=parse_images,
            )
        raise ValueError(f"Unsupported file extension {ext!r}.")


def build_quick_ingestion_service(settings: Settings | None = None) -> QuickIngestionService:
    """Construct a QuickIngestionService wired with parsers and storage (no embeddings)."""
    cfg = settings or get_settings()
    storage = build_storage_backend(cfg)
    renderer = LibreOfficeRenderer(cfg)
    pdf_parser = PdfParser(max_pages=cfg.max_document_pages)
    pptx_parser = PptxParser(renderer=renderer, max_pages=cfg.max_document_pages)
    docx_parser = DocxParser(pdf_parser=pdf_parser, renderer=renderer)
    vision = build_vision_provider(cfg)
    enricher = VisionEnricher(vision, max_assets_per_doc=cfg.vision_max_assets_per_doc)
    return QuickIngestionService(
        storage=storage,
        pdf_parser=pdf_parser,
        pptx_parser=pptx_parser,
        docx_parser=docx_parser,
        ipynb_parser=IpynbParser(),
        image_parser=ImageParser(),
        vision_enricher=enricher,
    )
