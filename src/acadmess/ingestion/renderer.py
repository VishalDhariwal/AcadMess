"""Document rendering via headless LibreOffice (Docker) and PyMuPDF."""

import io
import resource
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Protocol

import fitz
from PIL import Image

from acadmess.config import Settings, get_settings


class RenderError(RuntimeError):
    """Raised when document rendering fails."""


class DocumentRenderer(Protocol):
    """Protocol for converting Office files to PDF and rendering page images."""

    def convert_to_pdf(self, source_path: Path) -> bytes:
        """Convert an Office file (.pptx, .docx) to PDF bytes."""
        ...

    def render_pdf_pages(
        self,
        pdf_bytes: bytes,
        *,
        dpi: int = 160,
        max_width: int = 1600,
        image_format: str = "webp",
    ) -> list[bytes]:
        """Render each PDF page into bounded-resolution image bytes."""
        ...


def render_pdf_bytes_to_images(
    pdf_bytes: bytes,
    *,
    dpi: int = 160,
    max_width: int = 1600,
    image_format: str = "webp",
) -> list[bytes]:
    """Render every page of ``pdf_bytes`` into compressed WebP or PNG bytes."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    rendered: list[bytes] = []
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    try:
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if img.width > max_width:
                ratio = max_width / float(img.width)
                img = img.resize(
                    (max_width, max(1, int(img.height * ratio))),
                    Image.Resampling.LANCZOS,
                )
            buf = io.BytesIO()
            fmt = image_format.upper()
            if fmt == "WEBP":
                img.save(buf, format="WEBP", quality=82, method=4)
            else:
                img.save(buf, format="PNG", optimize=True)
            rendered.append(buf.getvalue())
    finally:
        doc.close()

    return rendered


class LibreOfficeRenderer:
    """Converts .pptx and .docx files to PDF using headless LibreOffice."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def build_command(self, job_dir_name: str, input_filename: str) -> list[str]:
        """Build the soffice conversion command for Docker or local mode."""
        if self.settings.libreoffice_mode == "docker":
            container_dir = f"/work/{job_dir_name}"
            container_input = f"{container_dir}/{input_filename}"
            return [
                "docker",
                "compose",
                "exec",
                "-T",
                self.settings.libreoffice_service,
                "soffice",
                "--headless",
                "--norestore",
                "--convert-to",
                "pdf",
                "--outdir",
                container_dir,
                container_input,
            ]

        local_dir = self.settings.render_tmp_dir.resolve() / job_dir_name
        return [
            "soffice",
            "--headless",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            str(local_dir),
            str(local_dir / input_filename),
        ]

    def convert_to_pdf(self, source_path: Path) -> bytes:
        """Convert ``source_path`` to PDF bytes using LibreOffice."""
        if not source_path.is_file():
            raise FileNotFoundError(f"Source file not found: {source_path}")

        tmp_root = self.settings.render_tmp_dir.resolve()
        tmp_root.mkdir(parents=True, exist_ok=True)
        job_dir_name = f"job_{uuid.uuid4().hex[:12]}"
        job_dir = tmp_root / job_dir_name
        job_dir.mkdir(parents=True, exist_ok=True)

        staged_input = job_dir / source_path.name
        shutil.copy2(source_path, staged_input)
        cmd = self.build_command(job_dir_name, source_path.name)

        def apply_process_limits() -> None:
            resource.setrlimit(
                resource.RLIMIT_CPU,
                (self.settings.renderer_cpu_seconds, self.settings.renderer_cpu_seconds + 5),
            )
            memory_bytes = self.settings.renderer_memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.settings.renderer_timeout_seconds,
                check=False,
                preexec_fn=apply_process_limits
                if self.settings.libreoffice_mode == "local"
                else None,
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip()
                raise RenderError(
                    f"LibreOffice PDF conversion failed (exit {proc.returncode}): {detail}"
                )

            pdf_path = job_dir / f"{source_path.stem}.pdf"
            if not pdf_path.is_file():
                candidates = list(job_dir.glob("*.pdf"))
                if not candidates:
                    raise RenderError("LibreOffice succeeded but produced no PDF output.")
                pdf_path = candidates[0]
            return pdf_path.read_bytes()
        except FileNotFoundError as exc:
            raise RenderError(f"Renderer binary not available: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise RenderError("LibreOffice PDF conversion timed out.") from exc
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)

    def render_pdf_pages(
        self,
        pdf_bytes: bytes,
        *,
        dpi: int = 160,
        max_width: int = 1600,
        image_format: str = "webp",
    ) -> list[bytes]:
        return render_pdf_bytes_to_images(
            pdf_bytes, dpi=dpi, max_width=max_width, image_format=image_format
        )
