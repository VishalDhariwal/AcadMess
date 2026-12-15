"""Vision LLM enrichment abstraction with a zero-cost NoOp default."""

from typing import Literal, Protocol

from pydantic import BaseModel, Field


class VisionAnalysis(BaseModel):
    """Structured multimodal analysis produced for a diagram, chart, or equation."""

    asset_type: Literal["diagram", "chart", "equation", "table_image", "slide_visual", "image"]
    title: str
    description: str
    extracted_latex: str | None = None
    confidence: Literal["high", "medium", "low"] = "medium"
    searchable_terms: list[str] = Field(default_factory=list)


class VisionProvider(Protocol):
    """Interface for visual enrichment of extracted slide/page assets."""

    def analyze_image(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        context_text: str | None = None,
    ) -> VisionAnalysis | None:
        """Analyze an image and return structured metadata, or None when bypassed."""
        ...


class NoOpVisionProvider:
    """Default provider while Vision LLM enrichment is bypassed."""

    def analyze_image(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        context_text: str | None = None,
    ) -> VisionAnalysis | None:
        return None
