"""Factory for assembling the configured IngestionService."""

from acadmess.config import Settings, get_settings
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.ingestion.renderer import LibreOfficeRenderer
from acadmess.providers.vision import NoOpVisionProvider
from acadmess.storage.local import LocalFilesystemStorage


def build_ingestion_service(settings: Settings | None = None) -> IngestionService:
    """Construct an IngestionService wired with configured storage and parsers."""
    cfg = settings or get_settings()
    storage = LocalFilesystemStorage(cfg.storage_root)
    renderer = LibreOfficeRenderer(cfg)
    pdf_parser = PdfParser()
    pptx_parser = PptxParser(renderer=renderer)
    docx_parser = DocxParser(pdf_parser=pdf_parser, renderer=renderer)
    vision = NoOpVisionProvider()
    return IngestionService(
        storage=storage,
        pptx_parser=pptx_parser,
        pdf_parser=pdf_parser,
        docx_parser=docx_parser,
        vision_provider=vision,
    )
