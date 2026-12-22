"""Command-line interface for Acadmess."""

import json
import uuid
from pathlib import Path
from typing import Annotated, Literal

import typer
import uvicorn
from sqlalchemy import select
from sqlalchemy.engine import make_url

from acadmess.api.app import create_app
from acadmess.auth.policy import AccessDeniedError, AccessPolicy
from acadmess.auth.scope import AccessScope
from acadmess.config import get_settings
from acadmess.db.models import Document
from acadmess.db.session import check_database_extensions, create_db_engine, session_scope
from acadmess.ingestion.factory import build_ingestion_service
from acadmess.ingestion.vision_enricher import VisionEnricher
from acadmess.mcp.server import build_mcp_server
from acadmess.providers.embeddings import build_embedding_provider
from acadmess.providers.vision import build_vision_provider
from acadmess.retrieval.factory import build_embedding_indexer, build_retrieval_service
from acadmess.services.courses import CourseService
from acadmess.services.users import UserService
from acadmess.services.workspaces import WorkspaceService
from acadmess.storage.factory import build_storage_backend

app = typer.Typer(help="Acadmess: Personal Academic Knowledge Engine CLI")
db_app = typer.Typer(help="Database diagnostics and utilities")
subject_app = typer.Typer(help="Manage academic subjects/courses")
curriculum_app = typer.Typer(help="Map subjects to university programs and semesters")
unit_app = typer.Typer(help="Manage ordered lecture units within a subject")
ingest_app = typer.Typer(help="Ingest and inspect study materials")
index_app = typer.Typer(help="Compute and backfill vector embeddings")
search_app = typer.Typer(help="Test course-aware hybrid search")
mcp_app = typer.Typer(help="Run and configure the Acadmess MCP server")
api_app = typer.Typer(help="Run the FastAPI management API and Slide Inspector UI")
admin_app = typer.Typer(help="Bootstrap admin accounts")
user_app = typer.Typer(help="Manage users and course enrollments")
workspace_app = typer.Typer(help="Manage personal & university workspaces, invites, and quotas")
worker_app = typer.Typer(help="Run isolated background document-processing workers")
local_app = typer.Typer(help="Local deployment utilities")

app.add_typer(db_app, name="db")
app.add_typer(subject_app, name="subject")
app.add_typer(curriculum_app, name="curriculum")
app.add_typer(unit_app, name="unit")
app.add_typer(ingest_app, name="ingest")
app.add_typer(index_app, name="index")
app.add_typer(search_app, name="search")
app.add_typer(mcp_app, name="mcp")
app.add_typer(api_app, name="api")
app.add_typer(admin_app, name="admin")
app.add_typer(user_app, name="user")
app.add_typer(workspace_app, name="workspace")
app.add_typer(worker_app, name="worker")
app.add_typer(local_app, name="local")


@local_app.command("model-warm")
def local_model_warm() -> None:
    """Download/cache the configured local embedding model before first use."""
    cfg = get_settings()
    if cfg.deployment_mode != "local":
        raise typer.BadParameter("This command is only available in local deployment mode.")
    provider = build_embedding_provider(cfg)
    provider.embed_query("Acadmess local model readiness check")
    typer.echo(f"Embedding model ready: {provider.model_name}")


@app.command("info")
def info() -> None:
    """Display active configuration."""
    cfg = get_settings()
    safe_database_url = make_url(cfg.database_url).render_as_string(hide_password=True)
    typer.echo(f"Database URL: {safe_database_url}")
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
    university: Annotated[
        str, typer.Option("--university", help="University identifier")
    ] = "Default",
    term: Annotated[str | None, typer.Option("--term", help="Semester/term")] = None,
    description: Annotated[str | None, typer.Option("--description", help="Course summary")] = None,
) -> None:
    """Create a new course subject."""
    svc = CourseService()
    with session_scope() as session:
        subj = svc.create_subject(
            session,
            code=code,
            name=name,
            university=university,
            term=term,
            description=description,
        )
        typer.echo(f"Created subject [{subj.university}] {subj.code}: {subj.name} (id={subj.id})")


@subject_app.command("list")
def subject_list(
    term: Annotated[str | None, typer.Option("--term")] = None,
    university: Annotated[str | None, typer.Option("--university")] = None,
) -> None:
    """List registered subjects."""
    svc = CourseService()
    with session_scope() as session:
        subjects = svc.list_subjects(session, term=term, university=university)
        if not subjects:
            typer.echo("No subjects found.")
            return
        for subj in subjects:
            term_part = f" [{subj.term}]" if subj.term else ""
            typer.echo(f"[{subj.university}] {subj.code}: {subj.name}{term_part} (id={subj.id})")


@curriculum_app.command("assign")
def curriculum_assign(
    university: Annotated[str, typer.Option("--university", help="University name")],
    program: Annotated[str, typer.Option("--program", help="Degree/program, e.g. B.Tech CSE")],
    semester: Annotated[int, typer.Option("--semester", help="Semester 1-8")],
    subject: Annotated[str, typer.Option("--subject", help="Subject code")],
    elective: Annotated[bool, typer.Option("--elective", help="Mark as elective course")] = False,
    group: Annotated[
        str | None, typer.Option("--group", help="Optional elective group label")
    ] = None,
) -> None:
    """Assign a subject to a university program semester (core or elective)."""
    svc = CourseService()
    with session_scope() as session:
        offering = svc.assign_semester_course(
            session,
            university=university,
            program=program,
            semester=semester,
            subject_code=subject,
            is_elective=elective,
            elective_group=group,
        )
        kind = "elective" if offering.is_elective else "core"
        typer.echo(
            f"Assigned {subject.upper()} to {offering.university} | {offering.program} | "
            f"Sem {offering.semester} ({kind})"
        )


@curriculum_app.command("list")
def curriculum_list(
    university: Annotated[str | None, typer.Option("--university")] = None,
    program: Annotated[str | None, typer.Option("--program")] = None,
    semester: Annotated[int | None, typer.Option("--semester")] = None,
) -> None:
    """List planned semester course offerings."""
    svc = CourseService()
    with session_scope() as session:
        rows = svc.list_semester_courses(
            session, university=university, program=program, semester=semester
        )
        if not rows:
            typer.echo("No semester offerings found.")
            return
        for row in rows:
            kind = "elective" if row.is_elective else "core"
            typer.echo(
                f"[{row.university}] {row.program} | Sem {row.semester} | "
                f"{row.subject.code}: {row.subject.name} ({kind})"
            )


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
    text_only: Annotated[
        bool, typer.Option("--text-only", help="Skip image parsing, rendering, and OCR")
    ] = False,
    deep: Annotated[
        bool,
        typer.Option(
            "--deep",
            help="Use Docling deep layout/table/equation extraction for PDFs and DOCX",
        ),
    ] = False,
    no_embed: Annotated[
        bool, typer.Option("--no-embed", help="Skip computing vector embeddings during ingestion")
    ] = False,
    force: Annotated[
        bool, typer.Option("--force", help="Re-ingest even if file SHA-256 matches")
    ] = False,
) -> None:
    """Ingest a PDF, PPTX, or DOCX study file into the knowledge engine."""
    service = build_ingestion_service(with_embeddings=not no_embed)
    with session_scope() as session:
        result = service.ingest_file(
            session,
            file_path,
            subject_code=subject,
            unit_order=unit,
            doc_type=doc_type,
            doc_order=doc_order,
            title=title,
            render_pages=not (no_render or text_only),
            parse_images=not text_only,
            deep_extraction=deep,
            embed=not no_embed,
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


@ingest_app.command("enrich")
def ingest_enrich(
    document_id: Annotated[str, typer.Argument(help="Document UUID")],
    force: Annotated[
        bool, typer.Option("--force", help="Re-analyze already enriched assets")
    ] = False,
) -> None:
    """Run Vision LLM enrichment on an already-ingested document."""
    cfg = get_settings()
    provider = build_vision_provider(cfg)
    if not provider.is_active:
        typer.secho(
            "Vision enrichment is inactive (ACADMESS_VISION_PROVIDER=noop). "
            "Set ACADMESS_VISION_PROVIDER=gemini and ACADMESS_GEMINI_API_KEY in .env to enable.",
            fg=typer.colors.YELLOW,
        )
        return

    doc_uuid = uuid.UUID(document_id)
    enricher = VisionEnricher(provider, max_assets_per_doc=cfg.vision_max_assets_per_doc)
    storage = build_storage_backend(cfg)
    with session_scope() as session:
        res = enricher.enrich_stored_document(session, storage, doc_uuid, force=force)
        typer.echo(
            f"Enriched doc {res.document_id}: "
            f"{res.enriched_assets} existing assets updated, "
            f"{res.created_slide_assets} slide visuals added."
        )


@index_app.command("backfill")
def index_backfill(
    subject: Annotated[
        str | None, typer.Option("--subject", help="Optional subject code filter")
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Re-embed rows that already have embeddings")
    ] = False,
) -> None:
    """Compute missing vector embeddings for chunks, tables, and visual assets."""
    indexer = build_embedding_indexer()
    with session_scope() as session:
        stats = indexer.backfill(session, subject_code=subject, force=force)
        typer.echo(
            f"Embedded {stats.chunks_embedded} chunks, "
            f"{stats.tables_embedded} tables, "
            f"{stats.assets_embedded} visual assets."
        )


@search_app.command("query")
def search_query(
    query: Annotated[str, typer.Argument(help="Search query")],
    subject: Annotated[str | None, typer.Option("--subject", help="Subject code filter")] = None,
    limit: Annotated[int, typer.Option("--limit", help="Maximum hits to show")] = 5,
    no_rerank: Annotated[
        bool, typer.Option("--no-rerank", help="Skip cross-encoder rerank")
    ] = False,
) -> None:
    """Run hybrid search (pgvector + FTS + pg_trgm + RRF) from the CLI."""
    service = build_retrieval_service(use_reranker=not no_rerank)
    with session_scope() as session:
        resp = service.search_materials(session, query, subject_code=subject, limit=limit)
        typer.echo(f"Status: {resp.status} | Evidence: {resp.evidence_strength}")
        if resp.guidance:
            typer.secho(resp.guidance, fg=typer.colors.YELLOW)
        for idx, hit in enumerate(resp.hits, start=1):
            c = hit.citation
            typer.echo(
                f"{idx}. [{c.subject_code}] {c.document_title} p.{c.page_number} "
                f"({c.slide_title or '-'}) score={hit.final_score:.4f} "
                f"visuals={hit.has_visuals}"
            )
            typer.echo(f"   {hit.snippet[:160].replace(chr(10), ' ')}")


@mcp_app.command("serve")
def mcp_serve(
    transport: Annotated[
        Literal["stdio", "streamable-http"],
        typer.Option(
            "--transport",
            help="MCP transport: stdio (Claude Desktop) or streamable-http (remote/ChatGPT)",
        ),
    ] = "stdio",
    host: Annotated[str, typer.Option("--host", help="Bind host for HTTP transport")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="Bind port for HTTP transport")] = 8000,
    stateless_http: Annotated[
        bool, typer.Option("--stateless-http", help="Run Streamable HTTP in stateless mode")
    ] = False,
    user_email: Annotated[
        str | None,
        typer.Option("--user-email", help="Run STDIO scoped to a specific user email"),
    ] = None,
) -> None:
    """Start the Acadmess read-only MCP server."""
    cfg = get_settings()
    scope_resolver = None
    if transport == "stdio":
        try:
            AccessPolicy.validate_stdio_access(cfg, user_email=user_email)
        except AccessDeniedError as exc:
            typer.secho(str(exc), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from exc

        if user_email:
            target_email = user_email

            def _scoped_stdio_resolver() -> AccessScope:
                with session_scope() as session:
                    return AccessPolicy.resolve_scope_for_email(session, target_email)

            scope_resolver = _scoped_stdio_resolver
        else:
            scope_resolver = AccessScope.owner_unrestricted

    server = build_mcp_server(
        cfg,
        host=host,
        port=port,
        stateless_http=stateless_http,
        scope_resolver=scope_resolver,
    )
    server.run(transport=transport)


@mcp_app.command("claude-config")
def mcp_claude_config() -> None:
    """Print a ready-to-paste Claude Desktop mcpServers JSON block."""
    repo_dir = str(Path.cwd().resolve())
    snippet = {
        "mcpServers": {
            "acadmess": {
                "command": "uv",
                "args": [
                    "--directory",
                    repo_dir,
                    "run",
                    "acadmess",
                    "mcp",
                    "serve",
                    "--transport",
                    "stdio",
                ],
            }
        }
    }
    typer.echo(json.dumps(snippet, indent=2))


@api_app.command("serve")
def api_serve(
    host: Annotated[str, typer.Option("--host", help="Bind host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="Bind port")] = 8080,
    with_mcp: Annotated[
        bool, typer.Option("--with-mcp/--no-mcp", help="Mount /mcp Streamable HTTP endpoint")
    ] = True,
) -> None:
    """Start the FastAPI management API and Slide Inspector web UI."""
    settings = get_settings()
    if settings.dev_owner_mode and host not in {"localhost", "127.0.0.1", "::1"}:
        raise typer.BadParameter(
            "ACADMESS_DEV_OWNER_MODE can only be used with a loopback bind host."
        )
    from acadmess.api.deps import ApiContainer

    fastapi_app = create_app(container=ApiContainer(settings=settings), mount_mcp=with_mcp)
    uvicorn.run(fastapi_app, host=host, port=port)


@worker_app.command("run")
def worker_run(
    poll_interval: Annotated[float, typer.Option("--poll-interval", min=0.1)] = 2.0,
    once: Annotated[bool, typer.Option("--once", help="Process at most one queued task")] = False,
) -> None:
    """Run the database-backed ingestion worker outside the public API process."""
    from acadmess.api.deps import ApiContainer

    worker = ApiContainer(settings=get_settings()).get_ingestion_worker()
    try:
        if once:
            worker.process_next_queued()
        else:
            worker.run_forever(poll_interval_seconds=poll_interval)
    finally:
        worker.shutdown(wait=True)


@admin_app.command("create")
def admin_create(
    email: Annotated[str, typer.Option("--email", help="Admin email")],
    name: Annotated[str, typer.Option("--name", help="Full name")],
    password: Annotated[
        str, typer.Option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    ],
    university: Annotated[str | None, typer.Option("--university")] = None,
) -> None:
    """Create an admin account able to manage courses and publish documents."""
    svc = UserService()
    with session_scope() as session:
        user = svc.create_user(
            session,
            email=email,
            password=password,
            full_name=name,
            role="admin",
            university=university,
        )
        typer.echo(f"Created admin user {user.email} (id={user.id})")


@user_app.command("create")
def user_create(
    email: Annotated[str, typer.Option("--email", help="User email")],
    name: Annotated[str, typer.Option("--name", help="Full name")],
    password: Annotated[str, typer.Option("--password", prompt=True, hide_input=True)],
    role: Annotated[str, typer.Option("--role", help="student|faculty|admin")] = "student",
    university: Annotated[str | None, typer.Option("--university")] = None,
    program: Annotated[str | None, typer.Option("--program")] = None,
    semester: Annotated[int | None, typer.Option("--semester")] = None,
) -> None:
    """Create a student, faculty, or admin account."""
    svc = UserService()
    with session_scope() as session:
        user = svc.create_user(
            session,
            email=email,
            password=password,
            full_name=name,
            role=role,
            university=university,
            program=program,
            current_semester=semester,
        )
        typer.echo(f"Created {user.role} {user.email} (id={user.id})")


@user_app.command("enroll")
def user_enroll(
    email: Annotated[str, typer.Option("--email", help="Student email")],
    subject: Annotated[str, typer.Option("--subject", help="Subject code")],
    university: Annotated[str, typer.Option("--university")] = "Default",
    status: Annotated[str, typer.Option("--status", help="active|dropped|completed")] = "active",
) -> None:
    """Enroll a user into a specific subject."""
    svc = UserService()
    with session_scope() as session:
        enr = svc.enroll_user(
            session,
            email=email,
            subject_code=subject,
            university=university,
            status=status,
        )
        typer.echo(
            f"Enrollment updated: user={email} subject={subject.upper()} status={enr.status}"
        )


@user_app.command("list")
def user_list(
    role: Annotated[str | None, typer.Option("--role", help="Filter by role")] = None,
) -> None:
    """List registered users."""
    svc = UserService()
    with session_scope() as session:
        users = svc.list_users(session, role=role)
        if not users:
            typer.echo("No users found.")
            return
        for u in users:
            scope_str = (
                f"{u.university or '-'} | {u.program or '-'} | Sem {u.current_semester or '-'}"
            )
            typer.echo(f"[{u.role}] {u.email} ({u.full_name}) -> {scope_str}")


@workspace_app.command("list")
def workspace_list(
    kind: Annotated[str | None, typer.Option("--kind", help="personal|university")] = None,
) -> None:
    """List workspaces and their configured quotas."""
    svc = WorkspaceService()
    with session_scope() as session:
        rows = svc.list_workspaces(session, kind=kind)
        if not rows:
            typer.echo("No workspaces found.")
            return
        for ws in rows:
            mb = round(ws.max_storage_bytes / (1024 * 1024), 1)
            typer.echo(
                f"[{ws.kind}] {ws.slug} ({ws.name}) | "
                f"limits: {mb} MB, {ws.max_documents} docs, {ws.max_pages} pages"
            )


@workspace_app.command("create")
def workspace_create(
    name: Annotated[str, typer.Option("--name", help="Workspace display name")],
    kind: Annotated[Literal["university", "personal"], typer.Option("--kind")] = "university",
    slug: Annotated[str | None, typer.Option("--slug")] = None,
) -> None:
    """Create a university or personal workspace."""
    svc = WorkspaceService()
    with session_scope() as session:
        ws = svc.create_workspace(session, name=name, kind=kind, slug=slug)
        typer.echo(f"Created [{ws.kind}] workspace {ws.slug} (id={ws.id})")


@workspace_app.command("quota")
def workspace_quota(
    slug: Annotated[str, typer.Option("--slug", help="Workspace slug")],
) -> None:
    """Show storage, document, and page usage for a workspace."""
    svc = WorkspaceService()
    with session_scope() as session:
        ws = svc.get_workspace(session, slug=slug)
        if ws is None:
            typer.secho(f"Workspace {slug!r} not found.", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        usage = svc.get_quota_usage(session, ws.id)
        typer.echo(
            f"Workspace {ws.slug}: {usage.used_mb}/{usage.max_mb} MB ({usage.percent_used}%), "
            f"{usage.used_documents}/{usage.max_documents} docs, "
            f"{usage.used_pages}/{usage.max_pages} pages"
        )


@workspace_app.command("assign-teacher")
def workspace_assign_teacher(
    workspace: Annotated[str, typer.Option("--workspace", help="Workspace slug")],
    email: Annotated[str, typer.Option("--email", help="Approved teacher email")],
    subject: Annotated[str | None, typer.Option("--subject", help="Optional subject code")] = None,
) -> None:
    """Approve a user as a teacher in a university workspace (and optionally assign a subject)."""
    ws_svc = WorkspaceService()
    user_svc = UserService()
    course_svc = CourseService()
    with session_scope() as session:
        ws = ws_svc.get_workspace(session, slug=workspace)
        if ws is None:
            typer.secho(f"Workspace {workspace!r} not found.", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        user = user_svc.get_by_email(session, email)
        if user is None:
            typer.secho(f"User {email!r} not found.", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        ws_svc.assign_member(session, workspace_id=ws.id, user_id=user.id, role="teacher")
        if subject:
            subj = course_svc.get_subject_by_code(session, subject, workspace_id=ws.id)
            if subj is None:
                subj = course_svc.get_subject_by_code(session, subject, university=ws.name)
            if subj is None:
                typer.secho(f"Subject {subject!r} not found.", fg=typer.colors.RED, err=True)
                raise typer.Exit(code=1)
            ws_svc.assign_subject_instructor(session, subject_id=subj.id, user_id=user.id)
        typer.echo(f"Assigned {user.email} as teacher in {ws.slug}")


@workspace_app.command("invite-create")
def workspace_invite_create(
    workspace: Annotated[str, typer.Option("--workspace", help="University workspace slug")],
    program: Annotated[str, typer.Option("--program", help="Degree/program")],
    semester: Annotated[int, typer.Option("--semester", help="Semester 1-8")],
    max_uses: Annotated[int | None, typer.Option("--max-uses")] = None,
) -> None:
    """Create a student invite code for joining a university workspace."""
    ws_svc = WorkspaceService()
    with session_scope() as session:
        ws = ws_svc.get_workspace(session, slug=workspace)
        if ws is None:
            typer.secho(f"Workspace {workspace!r} not found.", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        inv = ws_svc.create_student_invite_code(
            session,
            workspace_id=ws.id,
            program=program,
            semester=semester,
            max_uses=max_uses,
        )
        typer.echo(f"Invite code: {inv.code} ({ws.slug} | {inv.program} | Sem {inv.semester})")


if __name__ == "__main__":
    app()
