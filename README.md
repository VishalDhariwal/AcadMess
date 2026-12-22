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
- **No upload limits:** Index your entire semester's `.pptx`, `.pdf`, `.docx`, `.ipynb`, and image files once instead of hitting per-chat file upload caps.
- **No lost context across long chats:** Keep your course knowledge accessible across long conversations and brand-new chat threads without starting over.
- **No scattered materials across AI tools:** Maintain one unified academic library and connect it to **ChatGPT**, **Claude**, or any MCP-compatible assistant.
- **\$0 extra cost — just your laptop:** 100% free and open-source; runs locally with free Docker, local embeddings, and local PostgreSQL (no vector DB bills or extra API subscriptions).

**AcadMess does not build another chatbot.** Instead, it gives your existing AI assistants a structured, private academic retrieval layer:
1. **Upload once**: Organize subjects in **Library** (`.pdf`, `.pptx`, `.docx`, `.ipynb`, images) **or** drop standalone papers, reports, notebooks, and images into **Quick Upload** (no subjects or vector RAG needed).
2. **Connect your AI**: Link your workspace to ChatGPT (via HTTPS MCP + OAuth 2.1) or Claude Desktop (via local STDIO).
3. **Study on-syllabus**: Ask questions naturally — AcadMess retrieves only the relevant slides, notebook cells, images, tables, and speaker notes with exact source citations.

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
  .\start.cmd up
  ```
Open **`http://localhost:8000`** and click **Get started** — Local Edition initializes your private workspace automatically with no account or login needed.

### 3. Connect ChatGPT (Permanent URL with ngrok)
To connect ChatGPT, open `http://localhost:8000/ui/connect` and paste an ngrok authtoken. The app starts a permanent HTTPS MCP tunnel and saves the token for future restarts. `up` does not start a public tunnel when no token is saved.

#### Recommended: Set up directly in the UI (No terminal needed)
1. Open **`http://localhost:8000/ui/connect`**.
2. In the **Permanent URL with ngrok** card, click **Get ngrok token ↗** (opens [dashboard.ngrok.com/get-started/your-authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) to sign up/log in for free and copy your authtoken).
3. Paste your authtoken into the input box and click **Connect**.
4. Once it shows **Connected**, copy your permanent `https://<your-domain>.ngrok-free.dev/mcp/` URL right from the page — it is saved automatically and reused on every future restart.

#### Alternative: Terminal setup (Optional)
- **macOS / Linux**:
  ```bash
  ./start.sh ngrok-setup
  ```
- **Windows (PowerShell)**:
  ```powershell
  .\start.cmd ngrok-setup
  ```
Paste your ngrok authtoken when prompted. Every future `up` will automatically reuse the same URL.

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
  .\start.cmd claude-config local-owner@acadmess.invalid
  ```
Copy the printed `mcpServers` block into Claude Desktop's `claude_desktop_config.json` and restart Claude Desktop.

See [docs/LOCAL_EDITION.md](docs/LOCAL_EDITION.md) for backup, update (`./start.sh update`), reset, and privacy details.

---

## Key Features

- **Quick Upload (No-RAG Direct Read)**: Drop a standalone research paper, report, `.ipynb` notebook, or image with an editable filename-based title — processed immediately without creating subjects or building vector embeddings.
- **Course-Aware Library**: Organizes materials by `Subject` → ordered `CourseUnit` → `Document` → `Page/Slide` with draft/publish versioning and server-side pagination.
- **Multimodal Parsing (`.pptx`, `.pdf`, `.docx`, `.ipynb`, `.png`/`.jpg`/`.webp`)**:
  - **PPTX**: `python-pptx` reading-order text, native tables, embedded images, **speaker notes**, and headless LibreOffice slide rendering.
  - **PDF**: Fast `PyMuPDF` extraction by default, **Text only** mode (skip image/page renders), and optional **Deep extraction** (`Docling` layout/reading-order + `TableFormer` table extraction) + full-page WebP rendering.
  - **DOCX**: LibreOffice → PDF rendering with `python-docx` fallback.
  - **Jupyter Notebooks (`.ipynb`)**: Read-only JSON parsing of markdown, LaTeX, fenced code cells, optional cell outputs (`Include outputs`), and embedded plot images.
  - **Images**: Validated `.png`, `.jpg`, `.jpeg`, and `.webp` uploads normalized to WebP for direct inspection by ChatGPT/Claude.
- **Hybrid Search & Cross-Encoder Reranking (Library)**:
  - `pgvector` dense cosine search (`BAAI/bge-base-en-v1.5`, 768-dim) + PostgreSQL `tsvector` full-text + `pg_trgm` trigram search.
  - Reciprocal Rank Fusion (RRF) + `BAAI/bge-reranker-base` reranking (top 13).
  - **Ambiguity detection** and **evidence confidence gating** to flag out-of-syllabus queries.
- **Read-Only MCP Server (STDIO + Streamable HTTP)**:
  - Course Library tools: `list_subjects`, `get_course_outline`, `search_course_materials`, `search_visual_assets`, `get_slide_content`, `get_slide_image`, `get_related_slides`.
  - Quick Upload tools: `list_quick_documents`, `read_quick_document`, `get_quick_document_image`.
- **Slide & Quick Inspector UI**: Side-by-side rendered slide/page previews, extracted Markdown, speaker notes, tables, and visual asset editing.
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

## Local Development & Testing

For source development using [`uv`](https://docs.astral.sh/uv/) and Docker Compose (`docker-compose.yml`):

```bash
git clone https://github.com/VishalDhariwal/AcadMess.git
cd AcadMess
uv sync --extra dev
./start.sh up --build
```

Run linting, unit tests, and retrieval benchmarks:

```bash
uv run ruff check src tests alembic evals
uv run pytest tests/unit/ -v
uv run python evals/run_eval.py evals/dataset.example.jsonl
```

See [evals/BENCHMARKS.md](evals/BENCHMARKS.md) for retrieval accuracy & latency benchmarks.

---

## Author & Connect

Built by **Vishal Dhariwal**:
- **LinkedIn**: [linkedin.com/in/vishal-dhariwal](https://www.linkedin.com/in/vishal-dhariwal)
- **GitHub**: [github.com/VishalDhariwal](https://github.com/VishalDhariwal)
- **Repository**: [github.com/VishalDhariwal/AcadMess](https://github.com/VishalDhariwal/AcadMess)

## Contributing

Contributions, bug reports, and feature ideas are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, code style, and pull request guidelines, or open an issue on [GitHub Issues](https://github.com/VishalDhariwal/AcadMess/issues).

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
