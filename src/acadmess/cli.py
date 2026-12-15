"""Command-line interface for Acadmess."""

import uuid
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import select

from acadmess.config import get_settings
from acadmess.db.models import Document
from acadmess.db.session import check_database_extensions, create_db_engine, session_scope
from acadmess.ingestion.factory import build_ingestion_service
from acadmess.services.courses import CourseService

app = typer.Typer(help="Acadmess: Personal Academic Knowledge Engine CLI")
db_app = typer.Typer(help="Database diagnostics and utilities")
subject_app = typer.Typer(help="Manage academic subjects/courses")
unit_app = typer.Typer(help="Manage ordered lecture units within a subject")
ingest_app = typer.Typer(help="Ingest and inspect study materials")

app.add_typer(db_app, name="db")
app.add_typer(subject_app, name="subject")
app.add_typer(unit_app, name="unit")
app.add_typer(ingest_app, name="ingest")


@app.command("info")
def info() -> None:
    """Display active configuration."""
    cfg = get_settings()
    typer.echo(f"Database URL: {cfg.database_url}")
    typer.echo(f"Storage root: {cfg.storage_root}")
    typer.echo(f"Render tmp:   {cfg.render_tmp_dir}")
    typer.echo(f"Embedding:    {cfg.embedding_model} ({cfg.embedding_dim}-dim)")
    typer.echo(f"Vision:       {cfg.vision_provider}")
    typer.echo(f"LibreOffice:  {cfg.libreoffice_mode} ({cfg.libreoffice_service})")


@db_app.command("check")
def db_check() -> None:
    """Check PostgreSQL connectivity and required extensions."""
    engine = create_db_engine()
    try:
        exts = check_database_extensions(engine)
    except Exception as exc:
        typer.secho(f"Database check failed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"pgvector: {'OK' if exts['vector'] else 'MISSING'}")
    typer.echo(f"pg_trgm:  {'OK' if exts['pg_trgm'] else 'MISSING'}")
    if not all(exts.values()):
        raise typer.Exit(code=1)


@subject_app.command("create")
def subject_create(
    code: Annotated[str, typer.Option("--code", help="Course code, e.g. CS401")],
    name: Annotated[str, typer.Option("--name", help="Course name")],
    term: Annotated[str | None, typer.Option("--term", help="Semester/term")] = None,
    description: Annotated[
        str | None, typer.Option("--description", help="Course summary")
    ] = None,
) -> None:
    """Create a new course subject."""
    svc = CourseService()
    with session_scope() as session:
        subj = svc.create_subject(
            session, code=code, name=name, term=term, description=description
        )
        typer.echo(f"Created subject {subj.code}: {subj.name} (id={subj.id})")


@subject_app.command("list")
def subject_list(
    term: Annotated[str | None, typer.Option("--term")] = None,
) -> None:
    """List registered subjects."""
    svc = CourseService()
    with session_scope() as session:
        subjects = svc.list_subjects(session, term=term)
        if not subjects:
            typer.echo("No subjects found.")
            return
        for subj in subjects:
            term_part = f" [{subj.term}]" if subj.term else ""
            typer.echo(f"{subj.code}: {subj.name}{term_part} (id={subj.id})")


@unit_app.command("create")
def unit_create(
    subject: Annotated[str, typer.Option("--subject", help="Subject code, e.g. CS401")],
    order: Annotated[int, typer.Option("--order", help="1-based unit/lecture order")],
    title: Annotated[str, typer.Option("--title", help="Unit title")],
    summary: Annotated[str | None, typer.Option("--summary")] = None,
) -> None:
    """Create an ordered lecture unit inside a subject."""
    svc = CourseService()
    with session_scope() as session:
        unit = svc.create_unit(
            session,
            subject_code=subject,
            unit_order=order,
            title=title,
            summary=summary,
        )
        typer.echo(f"Created unit {unit.unit_order}: {unit.title} (id={unit.id})")


@ingest_app.command("file")
def ingest_file(
    file_path: Annotated[Path, typer.Argument(help="Path to .pdf, .pptx, or .docx file")],
    subject: Annotated[str, typer.Option("--subject", help="Subject code, e.g. CS401")],
    unit: Annotated[int | None, typer.Option("--unit", help="Optional unit order number")] = None,
    doc_type: Annotated[
        str, typer.Option("--doc-type", help="slides|textbook|notes|lab|paper")
    ] = "slides",
    doc_order: Annotated[
        int, typer.Option("--doc-order", help="Document sequence inside course/unit")
    ] = 0,
    title: Annotated[str | None, typer.Option("--title", help="Override document title")] = None,
    no_render: Annotated[
        bool, typer.Option("--no-render", help="Skip slide/page image rendering")
    ] = False,
    force: Annotated[
        bool, typer.Option("--force", help="Re-ingest even if file SHA-256 matches")
    ] = False,
) -> None:
    """Ingest a PDF, PPTX, or DOCX study file into the knowledge engine."""
    service = build_ingestion_service()
    with session_scope() as session:
        result = service.ingest_file(
            session,
            file_path,
            subject_code=subject,
            unit_order=unit,
            doc_type=doc_type,
            doc_order=doc_order,
            title=title,
            render_pages=not no_render,
            force=force,
        )
        status = "SKIPPED (unchanged)" if result.skipped else "INGESTED"
        typer.echo(
            f"[{status}] {result.title} (doc_id={result.document_id}) -> "
            f"{result.total_pages} pages, {result.total_chunks} chunks, "
            f"{result.total_tables} tables, {result.total_assets} assets"
        )
        if result.render_warning:
            typer.secho(f"Render warning: {result.render_warning}", fg=typer.colors.YELLOW)


@ingest_app.command("inspect")
def ingest_inspect(
    document_id: Annotated[str, typer.Argument(help="Document UUID")],
) -> None:
    """Print extracted pages, tables, assets, and chunks for an ingested document."""
    doc_uuid = uuid.UUID(document_id)
    with session_scope() as session:
        doc = session.scalar(select(Document).where(Document.id == doc_uuid))
        if doc is None:
            typer.secho(f"Document {document_id} not found.", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)

        typer.echo(
            f"{doc.title} [{doc.doc_type}] status={doc.ingestion_status} pages={doc.total_pages}"
        )
        for page in doc.pages:
            typer.echo(
                f"  Page {page.page_number}: title={page.slide_title!r} | "
                f"chunks={len(page.chunks)} tables={len(page.tables)} "
                f"assets={len(page.visual_assets)} image={bool(page.rendered_image_key)}"
            )


if __name__ == "__main__":
    app()
