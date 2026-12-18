# Acadmess — Personal Academic Knowledge Engine

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11–3.13](https://img.shields.io/badge/python-3.11--3.13-blue)

A local-first, course-aware, multimodal academic knowledge base exposed via **MCP** (Model Context Protocol) and **FastAPI** so AI assistants like **Claude Desktop** and **ChatGPT** can tutor you using your own university slides, PDFs, and Word documents—instead of generic, off-syllabus answers.

---

## Why Acadmess?

General-purpose LLMs know a subject broadly, but they don't know *your* professor's syllabus order, definitions, notation, diagrams, or worked examples. Uploading dozens of files into every chat wastes context and breaks across conversations.

Acadmess keeps your course materials in one persistent, structured knowledge engine and lets any compatible AI assistant retrieve **only the relevant slides, tables, speaker notes, and slide images** on demand.

---

## Key Features

- **Course-Aware Hierarchy**: Organizes materials by `Subject` → ordered `CourseUnit` → `Document` → `Page/Slide`, supporting *"teach me from the beginning"* workflows.
- **Multimodal Preservation (`.pptx`, `.pdf`, `.docx`)**:
  - **PPTX**: Native `python-pptx` extraction (reading-order text, native tables, embedded images, **speaker notes**, Office math flags) + headless Docker LibreOffice slide rendering.
  - **PDF**: `Docling` layout, reading-order, and `TableFormer` table extraction + `PyMuPDF` full-page rendering and figure/equation cropping.
  - **DOCX**: LibreOffice → PDF rendering with `python-docx` fallback.
- **Hybrid Retrieval & Trust Pipeline**:
  - `pgvector` dense cosine search (`BAAI/bge-base-en-v1.5`, 768-dim) + PostgreSQL `tsvector` full-text + `pg_trgm` trigram search.
  - Reciprocal Rank Fusion (RRF) + cross-encoder reranking (`BAAI/bge-reranker-base`).
  - **Subject ambiguity detection** (asks to clarify when unscoped queries span multiple courses) and **evidence confidence gating** (flags weak/out-of-syllabus coverage).
- **Read-Only MCP Server (STDIO + Streamable HTTP)**:
  - `list_subjects`, `get_course_outline`, `search_course_materials`, `search_visual_assets`, `get_slide_content` (up to 8-page ranges), `get_slide_image` (returns rendered slide/asset `PNG`), and `get_related_slides`.
- **FastAPI Management API & Side-by-Side Slide Inspector UI**:
  - Upload files, manage courses/units, view rendered slide images side-by-side with extracted Markdown/speaker notes/tables, and edit visual asset descriptions.
- **Optional Vision LLM Enrichment**:
  - Inactive by default (`ACADMESS_VISION_PROVIDER=noop`); pluggable `GeminiVisionProvider` ready when you want automated diagram & LaTeX descriptions.

---

## Architecture

```text
AI Assistants (Claude Desktop STDIO / ChatGPT Streamable HTTP)
                        │
                        ▼
             FastMCP Server (/mcp)
                        │
     ┌──────────────────┴──────────────────┐
     ▼                                     ▼
Core Retrieval & Context Engine      FastAPI Management API & Slide Inspector UI
(pgvector + FTS + pg_trgm + RRF)     (Upload, Reprocess, Inspect, Edit Assets)
     │                                     │
     └──────────────────┬──────────────────┘
                        ▼
   PostgreSQL 16 (pgvector + pg_trgm)  +  Local Storage (./data/storage)
                        ▲
                        │
   Async Multimodal Ingestion (Docling, PyMuPDF, python-pptx, Docker LibreOffice)
```

---

## Quickstart (Local-First)

### 1. Prerequisites
- Python **3.11–3.13** and [`uv`](https://docs.astral.sh/uv/)
- **Docker** & **Docker Compose**

### 2. Clone & Configure
```bash
git clone https://github.com/<your-username>/Acadmess.git
cd Acadmess
cp .env.example .env
uv sync --extra dev
```
`bootstrap.sh` generates a random local PostgreSQL password in the ignored `.env` file. Its development Compose overlay publishes PostgreSQL only on `127.0.0.1:5433`; the production Compose file does not publish a database port.

### 3. Start the Stack (One Command via `bootstrap.sh`)
Make sure `ngrok config add-authtoken <TOKEN>` has been run once (or set `NGROK_AUTHTOKEN` in `.env`), then run:
```bash
./bootstrap.sh up
```
What `./bootstrap.sh` handles automatically:
- Starts `postgres` (`pgvector` + `pg_trgm`) and `libreoffice` in Docker, plus `ngrok` in Docker (`--profile tunnel`).
- Reads the live `https://...` tunnel URL, writes `ACADMESS_PUBLIC_BASE_URL` into `.env`, applies Alembic migrations, starts `acadmess` natively on macOS **MPS GPU** (default, fastest on Apple Silicon), and runs `verify_oauth_live.py` when `ACADMESS_ORG_MODE=true`.
- When using `--docker`, starts the public API and a separate non-root ingestion worker. Uploaded files are queued in PostgreSQL and processed by that worker.

Useful `./bootstrap.sh` commands:
```bash
./bootstrap.sh up --no-tunnel       # Localhost only (no ngrok container)
./bootstrap.sh up --docker --build  # Run Acadmess API inside Docker too (CPU/Linux deployment)
./bootstrap.sh status               # Check containers, local PID, and live MCP URL
./bootstrap.sh logs [app|postgres|libreoffice|ngrok]
./bootstrap.sh verify               # Run live OAuth 2.1 + DCR smoke check
./bootstrap.sh restart              # Stop and restart everything
./bootstrap.sh down                 # Stop local server and all Docker containers
```

### Production and externally hosted PostgreSQL

Production deployments must set `ACADMESS_ENV_MODE=production`, a random 32+ character `ACADMESS_SESSION_SECRET`, an HTTPS `ACADMESS_PUBLIC_BASE_URL`, `ACADMESS_ALLOW_SELF_SCOPE=false`, and `ACADMESS_INGESTION_MODE=external`. Startup rejects weak or placeholder session/database credentials and development owner modes. Use the production `docker-compose.yml` directly; it has no published PostgreSQL port. For its bundled database, enable both `database` and `app` profiles. Prepare the persistent `data` directory as writable by UID/GID `10001:10001`, which the API and worker use.

For a no-login local owner console, explicitly set `ACADMESS_DEV_OWNER_MODE=true` in `.env` and start without a tunnel (`./bootstrap.sh up --no-tunnel`). The setting is limited to loopback URLs, rejected in production, and bootstrap refuses to launch a public tunnel while it is enabled.

For Supabase or another hosted PostgreSQL service, put the connection URL in the deployment secret `ACADMESS_EXTERNAL_DATABASE_URL` when running the Compose app/worker profile (or `ACADMESS_DATABASE_URL` for a native process). Use the provider's TLS-enabled connection URL, URL-encode special characters in the password, and keep the URL out of source control and shell history. PostgreSQL is in the optional `database` Compose profile, so do not enable that profile when using the hosted service.

### 4. Ingest Study Materials (`.pdf`, `.pptx`, `.docx`)
**Via CLI:**
```bash
uv run acadmess subject create --code CS401 --name "Natural Language Processing" --term "Fall 2026"
uv run acadmess unit create --subject CS401 --order 1 --title "Tokenization & Language Models"
uv run acadmess ingest file path/to/lecture01.pptx --subject CS401 --unit 1 --doc-order 1
```

**Or via Web Dashboard & Slide Inspector UI:**
```bash
uv run acadmess api serve --host 127.0.0.1 --port 8080
```
Open `http://127.0.0.1:8080` to create courses, upload files, and inspect rendered slides side-by-side with extracted text, tables, and speaker notes.

### 5. Connect an AI Assistant

#### Claude Desktop (Local STDIO)
```bash
uv run acadmess mcp claude-config
```
Paste the printed JSON into `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) and restart Claude Desktop.

#### ChatGPT Web (Streamable HTTP via Tunnel)
1. Start the server: `uv run acadmess api serve --host 127.0.0.1 --port 8080`
2. Expose it over HTTPS (e.g. Cloudflare Tunnel):
   ```bash
   cloudflared tunnel --url http://127.0.0.1:8080 --http-host-header localhost:8080 --protocol http2
   ```
   *(If `trycloudflare.com` quick tunnels fail or fail DNS lookup, retry once or use a named tunnel / `ngrok http 8080`.)*
3. Add the generated `https://<tunnel-url>/mcp/` in ChatGPT's custom MCP connector settings. *(Use `ACADMESS_API_BEARER_TOKEN` in `.env` for single-user Bearer auth, or enable Organization OAuth mode below.)*

### 6. Organization Mode (University Multi-Tenant OAuth 2.1 + Semester Isolation)

When sharing one Acadmess instance across a university or cohort, Organization Mode enforces strict current-semester and elective isolation per student using OAuth 2.1 + PKCE + Dynamic Client Registration (DCR):

1. **Create an Admin & Configure `.env`**:
   ```bash
   uv run acadmess admin create --email admin@uni.edu --name "Admin" --university "MyUniversity"
   ```
   Set in `.env`:
   ```dotenv
   ACADMESS_ENV_MODE=dev                  # switch to "production" with a >=32-char ACADMESS_SESSION_SECRET later
   ACADMESS_ORG_MODE=true
   ACADMESS_ALLOW_SELF_SCOPE=true         # testing mode: students select (University, Program, Semester, Electives) on /oauth/login
   ACADMESS_STDIO_OWNER_MODE=true         # optional: allow local owner Claude Desktop STDIO access in dev
   ACADMESS_PUBLIC_BASE_URL=https://<your-tunnel-url>.trycloudflare.com
   ```
2. **Plan Semester Curriculum, Workspaces & Publish Courses**:
   - Sign up or sign in at `http://127.0.0.1:8080/login` (`/signup` creates a private 100 MB Personal Workspace automatically; entering a student invite code also enrolls you in that University semester).
   - University Admins manage teachers, student invite codes, and semester offerings (`uv run acadmess curriculum assign --university ... --program ... --semester 5 --subject ... [--elective]`), while approved Teachers manage & publish their assigned subjects.
3. **Connect ChatGPT / Claude via OAuth + Tunnel**:
   - Start Acadmess with either ngrok or a fixed Cloudflare Named Tunnel:
     ```bash
     ./bootstrap.sh up --tunnel ngrok
     # Or with a persistent custom domain (requires CLOUDFLARE_TUNNEL_TOKEN + ACADMESS_PUBLIC_BASE_URL in .env):
     ./bootstrap.sh up --tunnel cloudflare-named
     ```
   - In ChatGPT **Add custom MCP server**, set URL to `https://<tunnel-or-domain>/mcp/`, Authentication to **OAuth**, expand **Advanced OAuth settings**, and click **Retry discovery** so ChatGPT auto-discovers `/.well-known/oauth-protected-resource/mcp`, `/.well-known/oauth-authorization-server`, and `/register`.
   - Complete sign-in/consent at `/oauth/login`, select which workspace(s) (Personal and/or University) to expose, and start studying. Each student's MCP session only sees published materials for their enrolled current-semester core and selected elective courses.
4. **Local STDIO for Personal Use vs Scoped Student**:
   - Owner access (when `ACADMESS_ENV_MODE=dev` and `ACADMESS_STDIO_OWNER_MODE=true`): `uv run acadmess mcp serve --transport stdio`
   - Scoped student access: `uv run acadmess mcp serve --transport stdio --user-email student@uni.edu`
5. **Production & Azure Cloud Prep**:
   - Set `ACADMESS_ENV_MODE=production`, `ACADMESS_ALLOW_SELF_SCOPE=false`, `ACADMESS_STDIO_OWNER_MODE=false`, and a 32+ character `ACADMESS_SESSION_SECRET` (Acadmess fails closed at startup if any insecure dev toggle remains enabled). Enroll verified students via `uv run acadmess user create` and `uv run acadmess user enroll` or admin-issued invite codes.
   - To store uploads and rendered slide images in Azure Blob Storage instead of local disk, install the Azure SDK (`uv add azure-storage-blob`) and set `ACADMESS_STORAGE_BACKEND=azure_blob`, `ACADMESS_AZURE_STORAGE_CONNECTION_STRING=...`, and `ACADMESS_AZURE_STORAGE_CONTAINER=acadmess`.

### 7. Optional: Enable Gemini Vision Enrichment Later
Vision enrichment is disabled by default (`ACADMESS_VISION_PROVIDER=noop`). To enable it later:
1. Set `ACADMESS_VISION_PROVIDER=gemini` and `ACADMESS_GEMINI_API_KEY=...` in `.env`.
2. Run `uv run acadmess ingest enrich <document_id>` and `uv run acadmess index backfill`.

---

## Testing & Evaluations

```bash
uv run ruff check src tests alembic evals
uv run pytest -v
uv run python evals/run_eval.py evals/dataset.example.jsonl
```

---

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, architecture notes, and pull request guidelines.

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
