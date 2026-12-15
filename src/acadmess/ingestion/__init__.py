"""Multimodal document ingestion package."""

from acadmess.ingestion.chunker import build_context_prefix, chunk_page
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.factory import build_ingestion_service
from acadmess.ingestion.models import (
    ChunkDraft,
    ExtractedAsset,
    ExtractedDocument,
    ExtractedPage,
    ExtractedTable,
)
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionResult, IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.ingestion.renderer import LibreOfficeRenderer, RenderError
from acadmess.ingestion.vision_enricher import EnrichResult, VisionEnricher

__all__ = [
    "ChunkDraft",
    "DocxParser",
    "EnrichResult",
    "ExtractedAsset",
    "ExtractedDocument",
    "ExtractedPage",
    "ExtractedTable",
    "IngestionResult",
    "IngestionService",
    "LibreOfficeRenderer",
    "PdfParser",
    "PptxParser",
    "RenderError",
    "VisionEnricher",
    "build_context_prefix",
    "build_ingestion_service",
    "chunk_page",
]
