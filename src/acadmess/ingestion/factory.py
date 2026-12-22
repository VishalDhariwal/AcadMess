"""Factory for assembling the configured IngestionService."""

from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy.orm import Session

from acadmess.config import Settings, get_settings
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.image_parser import ImageParser
from acadmess.ingestion.ipynb_parser import IpynbParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.ingestion.renderer import LibreOfficeRenderer
from acadmess.ingestion.vision_enricher import VisionEnricher
from acadmess.providers.vision import build_vision_provider
from acadmess.retrieval.factory import build_embedding_indexer
from acadmess.storage.factory import build_storage_backend


def build_ingestion_service(
    settings: Settings | None = None,
    *,
    with_embeddings: bool = True,
    progress_session_provider: Callable[[], AbstractContextManager[Session]] | None = None,
) -> IngestionService:
    """Construct an IngestionService wired with configured storage and parsers."""
    cfg = settings or get_settings()
    storage = build_storage_backend(cfg)
    renderer = LibreOfficeRenderer(cfg)
    pdf_parser = PdfParser(max_pages=cfg.max_document_pages)
    pptx_parser = PptxParser(renderer=renderer, max_pages=cfg.max_document_pages)
    docx_parser = DocxParser(pdf_parser=pdf_parser, renderer=renderer)
    ipynb_parser = IpynbParser()
    image_parser = ImageParser()
    vision = build_vision_provider(cfg)
    enricher = VisionEnricher(vision, max_assets_per_doc=cfg.vision_max_assets_per_doc)
    indexer = build_embedding_indexer(cfg) if with_embeddings else None
    return IngestionService(
        storage=storage,
        pptx_parser=pptx_parser,
        pdf_parser=pdf_parser,
        docx_parser=docx_parser,
        ipynb_parser=ipynb_parser,
        image_parser=image_parser,
        vision_provider=vision,
        vision_enricher=enricher,
        embedding_indexer=indexer,
        progress_session_provider=progress_session_provider,
    )
