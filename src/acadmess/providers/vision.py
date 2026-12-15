"""Vision LLM enrichment abstraction with NoOp default and Gemini adapter."""

import base64
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel, Field

from acadmess.config import Settings, get_settings

GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

_VISION_PROMPT = """Analyze this academic lecture slide, diagram, chart, or equation.
Describe what is visually shown so a student and AI tutor can retrieve and understand it accurately:
- Identify the visual type (diagram, chart, equation, table_image, slide_visual, or image).
- Give a concise descriptive title.
- Explain components, labels, arrows, axes/trends, or step-by-step flow in `description`.
- If mathematical notation or equations appear, provide clean LaTeX in `extracted_latex`.
- Set `confidence` based on visual legibility; never invent illegible symbols.
- List important academic keywords in `searchable_terms`."""


class VisionProviderError(RuntimeError):
    """Raised when an active Vision LLM call fails."""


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

    @property
    def is_active(self) -> bool:
        """Return True if this provider performs active multimodal analysis."""
        ...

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
    """Default provider while Vision LLM enrichment is inactive in .env."""

    @property
    def is_active(self) -> bool:
        return False

    def analyze_image(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        context_text: str | None = None,
    ) -> VisionAnalysis | None:
        return None


class GeminiVisionProvider:
    """Gemini Vision REST adapter with structured JSON schema output."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gemini-2.5-flash",
        timeout: float = 45.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError(
                "ACADMESS_GEMINI_API_KEY is required when ACADMESS_VISION_PROVIDER=gemini."
            )
        self.api_key = api_key.strip()
        self.model = model
        self.timeout = timeout
        self._client = client

    @property
    def is_active(self) -> bool:
        return True

    def build_payload(
        self,
        image_bytes: bytes,
        *,
        mime_type: str,
        context_text: str | None = None,
    ) -> dict[str, Any]:
        """Construct the Gemini generateContent request payload."""
        prompt = _VISION_PROMPT
        if context_text:
            prompt += f"\n\nSurrounding slide context:\n{context_text.strip()[:600]}"

        encoded = base64.b64encode(image_bytes).decode("ascii")
        return {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime_type, "data": encoded}},
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {
                        "asset_type": {
                            "type": "STRING",
                            "enum": [
                                "diagram",
                                "chart",
                                "equation",
                                "table_image",
                                "slide_visual",
                                "image",
                            ],
                        },
                        "title": {"type": "STRING"},
                        "description": {"type": "STRING"},
                        "extracted_latex": {"type": "STRING", "nullable": True},
                        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
                        "searchable_terms": {
                            "type": "ARRAY",
                            "items": {"type": "STRING"},
                        },
                    },
                    "required": [
                        "asset_type",
                        "title",
                        "description",
                        "confidence",
                        "searchable_terms",
                    ],
                },
            },
        }

    def analyze_image(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        context_text: str | None = None,
    ) -> VisionAnalysis | None:
        url = GEMINI_ENDPOINT_TEMPLATE.format(model=self.model)
        payload = self.build_payload(
            image_bytes, mime_type=mime_type, context_text=context_text
        )
        headers = {"x-goog-api-key": self.api_key}

        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            resp = client.post(url, json=payload, headers=headers)
            if resp.status_code >= 400:
                raise VisionProviderError(
                    f"Gemini Vision API returned {resp.status_code}: {resp.text[:300]}"
                )
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise VisionProviderError("Gemini Vision API returned no candidates.")
            parts = candidates[0].get("content", {}).get("parts") or []
            if not parts or "text" not in parts[0]:
                raise VisionProviderError("Gemini Vision API response missing text payload.")
            return VisionAnalysis.model_validate_json(parts[0]["text"])
        except VisionProviderError:
            raise
        except Exception as exc:
            raise VisionProviderError(f"Gemini Vision analysis failed: {exc}") from exc
        finally:
            if owns_client:
                client.close()


def build_vision_provider(settings: Settings | None = None) -> VisionProvider:
    """Instantiate the configured VisionProvider (NoOp when inactive)."""
    cfg = settings or get_settings()
    if cfg.vision_provider == "gemini":
        return GeminiVisionProvider(
            api_key=cfg.gemini_api_key or "",
            model=cfg.gemini_vision_model,
        )
    return NoOpVisionProvider()
