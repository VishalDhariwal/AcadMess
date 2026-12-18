<div align="center">
  <img src="docs/assets/acadmess-logo-readme.png" alt="AcadMess Logo" width="96" />
  <h1>AcadMess</h1>
  <p><strong>Your study materials. Every AI. One academic knowledge base.</strong></p>
  <p>
    A local-first, course-aware, multimodal academic knowledge engine exposed via
    <strong>MCP (Model Context Protocol)</strong> and <strong>FastAPI</strong> — so ChatGPT and Claude
    tutor you from your own lecture slides, PDFs, and notes instead of generic answers.
  </p>

  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" /></a>
    <img src="https://img.shields.io/badge/python-3.11--3.13-blue" alt="Python 3.11–3.13" />
    <a href="https://hub.docker.com/r/vi5ha1/acadmess"><img src="https://img.shields.io/badge/Docker%20Hub-vi5ha1%2Facadmess-2496ED?logo=docker&logoColor=white" alt="Docker Hub" /></a>
    <img src="https://img.shields.io/badge/MCP-Streamable%20HTTP%20%2B%20STDIO-7c3aed" alt="MCP Compatible" />
  </p>

  <p>
    <a href="#quick-start-local-edition">Quick Start</a> •
    <a href="#why-acadmess">Why AcadMess</a> •
    <a href="#key-features">Features</a> •
    <a href="#architecture">Architecture</a> •
    <a href="#future-working-scope-developer--hosted-setup">Future Scope</a> •
    <a href="#contributing">Contributing</a>
  </p>
</div>

<p align="center">
  <img src="docs/assets/acadmess-local-preview.jpg" alt="AcadMess Local Edition" width="760" />
</p>

---

## Why AcadMess?

Studying for exams with AI usually breaks down in four ways — **AcadMess solves all four:**
- **No upload limits:** Index your entire semester's `.pptx`, `.pdf`, and `.docx` files once instead of hitting per-chat file upload caps.
- **No lost context across long chats:** Keep your course knowledge accessible across long conversations and brand-new chat threads without starting over.
- **No scattered materials across AI tools:** Maintain one unified academic library and connect it to **ChatGPT**, **Claude**, or any MCP-compatible assistant.
- **\$0 extra cost — just your laptop:** 100% free and open-source; runs locally with free Docker, local embeddings, and local PostgreSQL (no vector DB bills or extra API subscriptions).

**AcadMess does not build another chatbot.** Instead, it gives your existing AI assistants a structured, private academic retrieval layer:
1. **Upload once**: Add your subjects and upload `.pdf`, `.pptx`, or `.docx` lecture materials.
2. **Connect your AI**: Link your workspace to ChatGPT (via HTTPS MCP + OAuth 2.1) or Claude Desktop (via local STDIO).
3. **Study on-syllabus**: Ask questions naturally — AcadMess retrieves only the relevant slides, tables, speaker notes, and slide images with exact source citations.

---

## Quick Start (Local Edition)

Run the full AcadMess stack on your laptop **without installing Python, PostgreSQL, `uv`, or document-processing libraries**. Pre-built multi-arch Docker Hub images (`linux/arm64` for Apple Silicon & `linux/amd64` for Windows/Intel) are pulled automatically, with **unlimited local storage and documents**.

### Prerequisites
- [**Docker Desktop**](https://www.docker.com/products/docker-desktop/) (macOS / Windows) or **Docker Engine + Docker Compose v2** (Linux) — running before you start.
- *(Optional)* A free [**ngrok**](https://ngrok.com) account if you want a permanent ChatGPT MCP URL across restarts.

### 1. Get the launcher bundle
- **No `git` needed**: Download and unzip **`acadmess-local.zip`** from [**GitHub Releases**](https://github.com/VishalDhariwal/AcadMess/releases).
- **Or clone the repository**:
  ```bash
  git clone https://github.com/VishalDhariwal/AcadMess.git
  cd AcadMess
  ```

### 2. Start AcadMess
- **macOS / Linux**:
  ```bash
  ./start.sh up
  ```
- **Windows (PowerShell)**:
  ```powershell
  ./start.ps1 up
  ```
Open **`http://localhost:8000`** and click **Get started** — Local Edition initializes your private workspace automatically with no account or login needed.

### 3. Connect ChatGPT (Permanent URL with ngrok)
By default, `up` starts a temporary Cloudflare Quick Tunnel (`trycloudflare.com`, whose URL changes on restart). Follow these exact one-time steps to get a **permanent HTTPS URL** that never changes across restarts:

#### macOS / Linux
1. Create a free account at [ngrok.com](https://ngrok.com) and copy your authtoken from [dashboard.ngrok.com/get-started/your-authtoken](https://dashboard.ngrok.com/get-started/your-authtoken).
2. Inside your unzipped `acadmess-local` (or cloned `AcadMess`) folder, make sure AcadMess is started (`./start.sh up`), then run:
   ```bash
   ./start.sh ngrok-setup
   ```
3. Paste your ngrok authtoken at the hidden prompt and press **Enter**.
4. Copy the printed permanent URL (`https://<your-domain>.ngrok-free.dev/mcp/`) — or find it anytime on `http://localhost:8000/ui/connect`. Every future `./start.sh up` will automatically reuse this same URL.

#### Windows (PowerShell)
1. Create a free account at [ngrok.com](https://ngrok.com) and copy your authtoken from [dashboard.ngrok.com/get-started/your-authtoken](https://dashboard.ngrok.com/get-started/your-authtoken).
2. Open PowerShell inside your unzipped `acadmess-local` (or cloned `AcadMess`) folder, make sure AcadMess is started (`.\start.ps1 up`), then run:
   ```powershell
   .\start.ps1 ngrok-setup
   ```
3. Paste your ngrok authtoken at the hidden prompt and press **Enter**.
4. Copy the printed permanent URL (`https://<your-domain>.ngrok-free.dev/mcp/`) — or find it anytime on `http://localhost:8000/ui/connect`. Every future `.\start.ps1 up` will automatically reuse this same URL.

#### Add AcadMess inside ChatGPT
1. Open `http://localhost:8000/ui/connect` (also includes a visual **ChatGPT Setup Guide** tab).
2. In ChatGPT, go to **Plugins** (or **Settings → Connectors**) → **+** → **Add custom MCP server**.
3. Set **Name** to `AcadMess`, keep **Server URL** selected, paste your `https://<your-domain>.ngrok-free.dev/mcp/` URL, keep **Authentication** as `OAuth`, check **I understand and want to continue**, and click **Create as a plugin**.
4. When ChatGPT opens AcadMess's authorization screen, enter the **One-time approval code** shown on `http://localhost:8000/ui/connect` and click **Authorize local workspace**.

### 4. Connect Claude Desktop (Local STDIO, no tunnel needed)
- **macOS / Linux**:
  ```bash
  ./start.sh claude-config local-owner@acadmess.invalid
  ```
- **Windows (PowerShell)**:
  ```powershell
  .\start.ps1 claude-config local-owner@acadmess.invalid
  ```
Copy the printed `mcpServers` block into Claude Desktop's `claude_desktop_config.json` and restart Claude Desktop.

See [docs/LOCAL_EDITION.md](docs/LOCAL_EDITION.md) for backup, update (`./start.sh update`), reset, and privacy details.

---

## Key Features

- **Course-Aware Hierarchy**: Organizes materials by `Subject` → ordered `CourseUnit` → `Document` → `Page/Slide` with draft/publish versioning.
- **Multimodal Parsing (`.pptx`, `.pdf`, `.docx`)**:
  - **PPTX**: `python-pptx` reading-order text, native tables, embedded images, **speaker notes**, and headless LibreOffice slide rendering.
  - **PDF**: `Docling` layout/reading-order + `TableFormer` table extraction + `PyMuPDF` full-page rendering and figure/equation cropping.
  - **DOCX**: LibreOffice → PDF rendering with `python-docx` fallback.
- **Hybrid Search & Cross-Encoder Reranking**:
  - `pgvector` dense cosine search (`BAAI/bge-base-en-v1.5`, 768-dim) + PostgreSQL `tsvector` full-text + `pg_trgm` trigram search.
  - Reciprocal Rank Fusion (RRF) + `BAAI/bge-reranker-base` reranking.
  - **Ambiguity detection** and **evidence confidence gating** to flag out-of-syllabus queries.
- **Read-Only MCP Server (STDIO + Streamable HTTP)**:
  - Exposes `list_subjects`, `get_course_outline`, `search_course_materials`, `search_visual_assets`, `get_slide_content`, `get_slide_image`, and `get_related_slides`.
- **Slide Inspector UI**: Side-by-side rendered slide previews, extracted Markdown, speaker notes, tables, and visual asset editing.
- **Multi-Tenant Workspaces (Hosted / Org Mode)**: Personal workspaces, Study Groups with 24-hour rotating invite codes, and University workspaces with Admin/Teacher/Student semester & elective isolation over OAuth 2.1 + PKCE + DCR.
- **Optional Vision Enrichment**: Disabled by default (`ACADMESS_VISION_PROVIDER=noop`); pluggable `GeminiVisionProvider` ready when enabled.

---

## Architecture

```text
AI Assistants (Claude Desktop STDIO / ChatGPT Streamable HTTP + OAuth 2.1)
                                │
                                ▼
                     FastMCP Server (/mcp/)
                                │
             ┌──────────────────┴──────────────────┐
             ▼                                     ▼
Core Retrieval & Context Engine      FastAPI Management API & Slide Inspector UI
(pgvector + FTS + pg_trgm + RRF)     (Upload, Versioning, Inspect, Edit Assets)
             │                                     │
             └──────────────────┬──────────────────┘
                                ▼
       PostgreSQL 16 (pgvector + pg_trgm)  +  Storage (Local / Azure Blob)
                                ▲
                                │
  Async Multimodal Ingestion (Docling, PyMuPDF, python-pptx, Docker LibreOffice)
```

---

## Future Working Scope: Developer & Hosted Setup

> **Status: Planned / Future Working Scope.** The current ready-to-use release is **AcadMess Local Edition** above. Cloud hosting, university multi-tenant rollouts, and production contributor workflows below are part of future working scope.

For local source development (native Apple Silicon **MPS** speed) or future hosted multi-tenant deployments, use `uv` and [`bootstrap.sh`](bootstrap.sh).

### 1. Prerequisites
- Python **3.11–3.13** and [`uv`](https://docs.astral.sh/uv/)
- **Docker** & **Docker Compose**

### 2. Clone & Configure
```bash
git clone https://github.com/VishalDhariwal/AcadMess.git
cd AcadMess
cp .env.example .env
uv sync --extra dev
```

### 3. Run with `bootstrap.sh`
```bash
./bootstrap.sh up                  # Postgres + LibreOffice + ngrok in Docker; native FastAPI/MPS on host
./bootstrap.sh up --no-tunnel      # Localhost only (no ngrok container)
./bootstrap.sh up --docker-app     # Run API & worker inside Docker
./bootstrap.sh status              # Check containers, local PID, and live MCP URL
./bootstrap.sh verify              # Run live OAuth 2.1 + DCR smoke check
./bootstrap.sh down                # Stop local server and all Docker containers
```

### Organization Mode & Production Notes
- **Organization Mode**: Set `ACADMESS_ORG_MODE=true` to enable University workspaces, Admin/Teacher/Student roles, invite codes, and strict semester/elective isolation over OAuth 2.1 + Dynamic Client Registration (DCR).
- **Production Security**: Set `ACADMESS_ENV_MODE=production`, a 32+ character `ACADMESS_SESSION_SECRET`, HTTPS `ACADMESS_PUBLIC_BASE_URL`, `ACADMESS_ALLOW_SELF_SCOPE=false`, and `ACADMESS_INGESTION_MODE=external`. Startup fails closed if any dev toggle remains enabled.
- **External Postgres / Azure Blob**: Supports `ACADMESS_EXTERNAL_DATABASE_URL` (e.g. Supabase) and `ACADMESS_STORAGE_BACKEND=azure_blob`.
- **Optional Vision Enrichment**: Set `ACADMESS_VISION_PROVIDER=gemini` and `ACADMESS_GEMINI_API_KEY=...`, then run `uv run acadmess ingest enrich <document_id>` and `uv run acadmess index backfill`.

---

## Testing & Evaluations

```bash
uv run ruff check src tests alembic evals
uv run pytest -v
uv run python evals/run_eval.py evals/dataset.example.jsonl
```

---

## Contributing

Contributions, bug reports, and feature ideas are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, code style, and pull request guidelines, or open an issue on [GitHub Issues](https://github.com/VishalDhariwal/AcadMess/issues).

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
