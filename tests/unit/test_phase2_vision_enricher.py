"""Unit tests for Phase 2 Vision enrichment (with inactive default preserved)."""

import json
import uuid
from pathlib import Path

import httpx
import pytest

from acadmess.config import Settings
from acadmess.db.models import Document, Page, VisualAsset
from acadmess.ingestion.models import ExtractedAsset, ExtractedDocument, ExtractedPage
from acadmess.ingestion.vision_enricher import VisionEnricher
from acadmess.providers.vision import (
    GeminiVisionProvider,
    NoOpVisionProvider,
    VisionAnalysis,
    VisionProviderError,
    build_vision_provider,
)
from acadmess.storage.local import LocalFilesystemStorage


class _StubVisionProvider:
    def __init__(self, analysis: VisionAnalysis) -> None:
        self.analysis = analysis
        self.calls = 0

    @property
    def is_active(self) -> bool:
        return True

    def analyze_image(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        context_text: str | None = None,
    ) -> VisionAnalysis | None:
        self.calls += 1
        return self.analysis


def test_default_settings_keep_vision_inactive() -> None:
    cfg = Settings()
    assert cfg.vision_provider == "noop"
    provider = build_vision_provider(cfg)
    assert isinstance(provider, NoOpVisionProvider)
    assert provider.is_active is False


def test_gemini_provider_requires_api_key() -> None:
    cfg = Settings(vision_provider="gemini", gemini_api_key="")
    with pytest.raises(ValueError, match="ACADMESS_GEMINI_API_KEY"):
        build_vision_provider(cfg)


def test_gemini_provider_parses_structured_json_via_mock_transport() -> None:
    expected_json = {
        "asset_type": "equation",
        "title": "Scaled Dot-Product Attention",
        "description": "Computes softmax over scaled query-key dot products multiplied by V.",
        "extracted_latex": (
            r"\text{Attention}(Q,K,V)=\text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V"
        ),
        "confidence": "high",
        "searchable_terms": ["attention", "softmax", "query", "key", "value"],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "test-key"
        body = json.loads(request.content.decode("utf-8"))
        assert "Scaled Dot-Product" in body["contents"][0]["parts"][0]["text"]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(expected_json)}]}}
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GeminiVisionProvider(api_key="test-key", client=client)
    res = provider.analyze_image(
        b"png-bytes", mime_type="image/png", context_text="Scaled Dot-Product Attention"
    )
    assert res is not None
    assert res.asset_type == "equation"
    assert res.confidence == "high"
    assert "softmax" in (res.extracted_latex or "")


def test_gemini_provider_raises_on_http_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="quota exceeded")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GeminiVisionProvider(api_key="test-key", client=client)
    with pytest.raises(VisionProviderError, match="429"):
        provider.analyze_image(b"png-bytes")


def test_vision_enricher_noop_makes_zero_changes() -> None:
    doc = ExtractedDocument(
        title="Lecture 5",
        source_mime_type="application/pdf",
        pages=[
            ExtractedPage(
                page_number=1,
                slide_title="Transformer Block",
                has_visuals=True,
                visual_complexity="high",
                rendered_image_bytes=b"webp",
                assets=[
                    ExtractedAsset(
                        asset_index=0, asset_type="diagram", image_bytes=b"png"
                    )
                ],
            )
        ],
    )
    enricher = VisionEnricher(NoOpVisionProvider())
    assert enricher.enrich_document(doc) == 0
    assert doc.pages[0].assets[0].description == ""
    assert doc.pages[0].assets[0].confidence == "unverified"


def test_vision_enricher_selectively_enriches_assets_and_complex_slides() -> None:
    analysis = VisionAnalysis(
        asset_type="diagram",
        title="Encoder-Decoder Architecture",
        description="Encoder stacks feed cross-attention keys and values into decoder blocks.",
        extracted_latex=None,
        confidence="high",
        searchable_terms=["encoder", "decoder", "cross-attention"],
    )
    stub = _StubVisionProvider(analysis)
    enricher = VisionEnricher(stub)

    doc = ExtractedDocument(
        title="Lecture 6",
        source_mime_type="application/pdf",
        pages=[
            ExtractedPage(page_number=1, slide_title="Text Only", visual_complexity="low"),
            ExtractedPage(
                page_number=2,
                slide_title="Diagram Crop",
                has_visuals=True,
                visual_complexity="medium",
                assets=[
                    ExtractedAsset(asset_index=0, asset_type="image", image_bytes=b"crop")
                ],
            ),
            ExtractedPage(
                page_number=3,
                slide_title="Vector Flowchart",
                has_visuals=True,
                visual_complexity="high",
                rendered_image_bytes=b"full-slide-webp",
            ),
        ],
    )

    calls = enricher.enrich_document(doc)
    assert calls == 2
    assert stub.calls == 2
    assert "cross-attention" in doc.pages[1].assets[0].description
    assert doc.pages[1].assets[0].confidence == "high"
    assert len(doc.pages[2].assets) == 1
    assert doc.pages[2].assets[0].title == "Encoder-Decoder Architecture"


def test_enrich_stored_document_updates_existing_and_creates_missing_slide_visuals(
    tmp_path: Path,
) -> None:
    storage = LocalFilesystemStorage(tmp_path)
    crop_key = "subjects/s1/docs/d1/assets/page_0001_asset_000.png"
    slide_key = "subjects/s1/docs/d1/pages/page_0002.webp"
    storage.save_bytes(crop_key, b"crop-bytes")
    storage.save_bytes(slide_key, b"slide-bytes")

    doc_id = uuid.uuid4()
    subj_id = uuid.uuid4()
    p1_id = uuid.uuid4()
    p2_id = uuid.uuid4()

    asset1 = VisualAsset(
        id=uuid.uuid4(),
        page_id=p1_id,
        document_id=doc_id,
        subject_id=subj_id,
        asset_index=0,
        asset_type="image",
        description="",
        image_storage_key=crop_key,
        confidence="unverified",
    )
    page1 = Page(
        id=p1_id,
        document_id=doc_id,
        page_number=1,
        slide_title="RNN Unrolled",
        raw_text="Unrolled RNN",
        has_visuals=True,
        visual_assets=[asset1],
    )
    page2 = Page(
        id=p2_id,
        document_id=doc_id,
        page_number=2,
        slide_title="LSTM Gates",
        raw_text="Forget, input, output gates",
        rendered_image_key=slide_key,
        has_visuals=True,
        visual_complexity="high",
        visual_assets=[],
    )
    doc = Document(
        id=doc_id,
        subject_id=subj_id,
        title="Lecture 3",
        doc_type="slides",
        source_filename="lec3.pptx",
        source_mime_type="application/pptx",
        file_sha256="abc",
        source_storage_key="src",
        pages=[page1, page2],
    )

    class _SessionStub:
        def __init__(self) -> None:
            self.added: list[object] = []

        def scalar(self, _stmt):
            return doc

        def add(self, obj: object) -> None:
            self.added.append(obj)

        def flush(self) -> None:
            pass

    analysis = VisionAnalysis(
        asset_type="diagram",
        title="LSTM Cell",
        description="Shows cell state conveyor and sigmoid gates.",
        extracted_latex="f_t = \\sigma(W_f [h_{t-1}, x_t])",
        confidence="high",
        searchable_terms=["LSTM", "forget gate"],
    )
    enricher = VisionEnricher(_StubVisionProvider(analysis))
    session = _SessionStub()
    res = enricher.enrich_stored_document(session, storage, doc_id)

    assert res.active is True
    assert res.enriched_assets == 1
    assert res.created_slide_assets == 1
    assert asset1.confidence == "high"
    assert "sigmoid gates" in asset1.description
    assert page2.has_equations is True
    assert len(session.added) == 1
