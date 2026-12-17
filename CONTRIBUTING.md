# Contributing to Acadmess

Thank you for contributing to **Acadmess**! Follow these rules and workflows so pull requests (PRs) are easy to review, test, and merge.

---

## 1. Before Opening a PR (Issues First)

- **Search first**: Check open issues and PRs to avoid duplicate work.
- **Discuss big changes**: For new features, schema changes, or MCP tool changes, open an issue first to align on the design before writing code.
- **Small fixes**: Bug fixes, test additions, and documentation improvements can go straight to a PR.
- **Bug reports**: Include your OS, Python version, steps to reproduce, and any relevant terminal/server logs.

---

## 2. Development Setup

### Prerequisites
- **Python 3.11–3.13** and [`uv`](https://docs.astral.sh/uv/)
- **Docker** & **Docker Compose** (for PostgreSQL 16 + `pgvector` + `pg_trgm`, and headless LibreOffice)

```bash
git clone https://github.com/<your-username>/Acadmess.git
cd Acadmess
cp .env.example .env
uv sync --extra dev
```

To test against live PostgreSQL + LibreOffice, first set a local database password. `bootstrap.sh up --no-tunnel` can generate it automatically; otherwise set `POSTGRES_PASSWORD` in `.env` and use the local-only Compose overlay:
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile database up -d --build postgres libreoffice
uv run alembic upgrade head
uv run acadmess db check
```

---

## 3. Branching & Commit Rules

1. **Always branch from `main`** — never commit directly to `main`.
2. **Use descriptive branch names**:
   - `feat/<short-description>` (new feature)
   - `fix/<short-description>` (bug fix)
   - `docs/<short-description>` (documentation)
   - `refactor/<short-description>` (code cleanup without behavior change)
   - `test/<short-description>` (tests or evals)
3. **Use clear commit messages** (Conventional Commits recommended):
   - `feat(ingestion): add markdown file parser`
   - `fix(mcp): handle missing slide image gracefully`
   - `docs: clarify docker port 5433 setup`
4. **Never commit secrets or personal data**:
   - Do **not** commit `.env`, API keys, `./data/`, uploaded university files, or database dumps.

---

## 4. Code & Architecture Rules

1. **Keep MCP tools read-only**: File uploads, deletions, and reprocessing belong in the FastAPI/CLI layer, not conversational MCP tools.
2. **Preserve provenance**: Every chunk, table, and visual asset must remain traceable to its `Subject`, `Document`, and `Page/Slide`.
3. **Program to interfaces**: Implement new embedding, reranker, vision, or storage backends behind the existing `Protocol` interfaces in `src/acadmess/providers/` and `src/acadmess/storage/`.
4. **Keep unit tests offline**: Unit tests in `tests/unit/` must pass without requiring paid APIs, HuggingFace downloads, or a running Postgres instance (stub/mock external boundaries).
5. **Follow linting & typing**: All code must pass `ruff` and match the existing Python 3.11+ type-annotated style.

---

## 5. How to Raise a Pull Request

### Step 1: Run All Checks Locally
Before pushing, run linting and tests and make sure everything passes with zero errors:
```bash
uv run ruff check src tests alembic evals
uv run pytest -v
```
*(If you modified database models, verify your Alembic migration generates cleanly and runs `upgrade` / `downgrade`.)*

### Step 2: Push Your Branch & Open a PR
```bash
git push -u origin <your-branch-name>
```
Open a Pull Request on GitHub targeting the **`main`** branch.

### Step 3: PR Description Rules
Every PR description should include:
- **Summary**: What does this PR change and why?
- **Linked Issue**: Reference the issue if applicable (e.g., `Closes #12`).
- **Type of Change**: Bug fix / Feature / Docs / Refactor / Tests.
- **How It Was Tested**: Exact commands run (e.g., `uv run pytest -v`, manual test in Slide Inspector UI, or MCP check) and results.
- **Screenshots** *(if UI changed)*: Before/after screenshots when modifying [inspector_ui.py](src/acadmess/api/inspector_ui.py).

---

## 6. Review & Merge Process

- **Keep PRs small and focused**: One feature or fix per PR makes reviews fast.
- **Respond to feedback**: Push follow-up commits to the same branch rather than opening a new PR.
- **Clean state**: Resolve merge conflicts with `main` before final merge. Maintainers will merge once all checks pass and review comments are resolved.

---

## Great Areas to Contribute

- **OAuth 2.1 / DCR for Remote MCP**: Built-in OAuth 2.1 authorization endpoints for ChatGPT/remote MCP clients.
- **Additional File Parsers**: `.ipynb`, `.md`, or multi-slide-per-page PDF handouts.
- **Storage Backends**: `AzureBlobStorage` or S3-compatible `StorageBackend`.
- **Retrieval Benchmarks**: Anonymized academic evaluation datasets in `evals/` and model comparisons.

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
