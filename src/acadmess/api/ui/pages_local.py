"""Public local-run information and redirects for the local edition."""

# Inline page markup and its small script are intentionally kept readable as templates.
# ruff: noqa: E501

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

router = APIRouter(tags=["local-edition"])


def _local_enabled(request: Request) -> bool:
    return request.app.state.container.settings.deployment_mode == "local"


def _require_local(request: Request) -> None:
    if not _local_enabled(request):
        raise HTTPException(status_code=404, detail="Not found.")


def render_local_home() -> str:
    """Render the local-mode welcome screen shown at the root URL."""
    return """<!doctype html><html lang="en"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Welcome to Acadmess</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:radial-gradient(ellipse at 80% 0,#eee9ff,transparent 42%),#f7f8fc;color:#111827;font:16px/1.6 system-ui,-apple-system,sans-serif}main{width:min(100%,720px);padding:clamp(28px,6vw,60px);border:1px solid #e2e8f0;border-radius:24px;background:#fff;box-shadow:0 24px 70px #17255412}h1{margin:12px 0;font-size:clamp(2.3rem,7vw,4.1rem);line-height:1.04;letter-spacing:-.06em}.eyebrow{color:#6250b5;font-size:.76rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase}p{max-width:580px;color:#64748b}.button{display:inline-flex;margin-top:14px;padding:12px 18px;border-radius:10px;background:#2563eb;color:#fff;font-weight:700;text-decoration:none}.note{margin-top:28px;padding-top:20px;border-top:1px solid #e8ebf1;font-size:.9rem}
</style></head><body><main><span class="eyebrow">Acadmess · Local</span><h1>Your academic library, on this computer.</h1>
<p>Your documents, search index, and workspace stay in this local installation. No Acadmess account or registration is needed.</p>
<a class="button" href="/app">Get started <span aria-hidden="true">&nbsp;→</span></a>
<p class="note">The local dashboard is private to this computer by default. Connecting an external AI assistant is optional.</p></main></body></html>"""


@router.get("/local", response_class=HTMLResponse)
def local_edition_page(request: Request) -> HTMLResponse:
    """Explain Local Edition separately from hosted accounts and workspaces."""
    if _local_enabled(request):
        return RedirectResponse(url="/app", status_code=302)
    return HTMLResponse(
        """<!doctype html><html lang="en"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="description" content="Run the Acadmess academic knowledge engine on your own computer." />
<title>Acadmess Local — Your academic library on your computer</title>
<style>
:root{font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#111827;background:#fff}*{box-sizing:border-box}body{margin:0;line-height:1.6}a{color:inherit;text-decoration:none}.wrap{width:min(1120px,calc(100% - 40px));margin:auto}.nav{height:76px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #e7eaf0}.brand{font-weight:800;font-size:1.1rem}.nav a:last-child,.button{display:inline-flex;align-items:center;justify-content:center;padding:11px 17px;border-radius:10px;background:#2563eb;color:white;font-weight:700}.hero{padding:88px 0 78px;background:radial-gradient(ellipse at 85% 5%,#eee9ff,transparent 45%),linear-gradient(180deg,#fff,#fbfbff)}.eyebrow{color:#6250b5;font-size:.76rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase}.hero h1{max-width:790px;margin:14px 0;font-size:clamp(2.7rem,6vw,4.5rem);line-height:1.03;letter-spacing:-.065em}.hero p{max-width:690px;color:#64748b;font-size:1.15rem}.actions{display:flex;flex-wrap:wrap;gap:12px;margin-top:25px}.secondary{border:1px solid #dbe1eb;background:#fff;color:#1f2937}.section{padding:65px 0;border-top:1px solid #f0f2f6}.section h2{font-size:clamp(1.7rem,3vw,2.35rem);letter-spacing:-.04em;margin:0 0 12px}.muted{color:#64748b}.compare{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:24px}.card{padding:23px;border:1px solid #e1e5ee;border-radius:16px;background:white;box-shadow:0 8px 24px #15233b08}.card h3{margin:0 0 9px}.card ul{padding-left:20px;margin-bottom:0;color:#475569}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:15px}.callout{padding:22px;border-radius:14px;background:#f6f4ff}.footer{padding:28px 0;color:#64748b;border-top:1px solid #e7eaf0;font-size:.86rem}@media(max-width:700px){.hero{padding:58px 0}.compare,.grid{grid-template-columns:1fr}.nav{height:66px}}
</style></head><body><header class="wrap nav"><a class="brand" href="/">Acadmess</a><a href="https://github.com/VishalDhariwal/AcadMess/archive/refs/heads/main.zip">Download Local Edition</a></header>
<main><section class="hero"><div class="wrap"><span class="eyebrow">A separate way to run Acadmess</span><h1>Your academic knowledge engine, on your computer.</h1><p>Acadmess Local runs the same academic search, document processing, and MCP tools on your own laptop. Your library stays in local Docker volumes that you control.</p><div class="actions"><a class="button" href="https://github.com/VishalDhariwal/AcadMess/archive/refs/heads/main.zip">Download Local Edition</a><a class="button secondary" href="https://github.com/VishalDhariwal/AcadMess/blob/main/docs/LOCAL_EDITION.md">Setup documentation</a></div></div></section>
<section class="section"><div class="wrap"><h2>Hosted or local — your choice</h2><p class="muted">Local Edition is a separate deployment mode, not another workspace type.</p><div class="compare"><article class="card"><h3>Hosted Acadmess</h3><p class="muted">Acadmess hosts the application and stores your library in the configured hosted infrastructure. Sign in from supported devices and use managed services.</p><ul><li>Access your account across devices</li><li>Hosted storage and operations</li><li>Connect compatible assistants to hosted MCP</li></ul></article><article class="card"><h3>Acadmess Local</h3><p class="muted">The app, database, uploaded files, embeddings, and model cache run in Docker on your computer.</p><ul><li>Keep your academic library in local persistent volumes</li><li>Run BGE embeddings and document processing locally</li><li>Use the dashboard at <code>http://localhost:8000</code></li></ul></article></div></div></section>
<section class="section"><div class="wrap"><h2>Designed for a personal laptop</h2><div class="grid"><article class="card"><h3>Local processing</h3><p class="muted">PDF, DOCX, and PPTX parsing, search, embeddings, and rendering run in local containers. No paid embedding or Gemini Vision API is required.</p></article><article class="card"><h3>Your files stay local</h3><p class="muted">Acadmess does not upload local documents to the hosted Acadmess cloud. Docker downloads application images and model weights during setup.</p></article><article class="card"><h3>Connect when you choose</h3><p class="muted">Claude can connect through a local MCP process. When you ask an external assistant a question, retrieved document passages are sent to that assistant to answer.</p></article></div></div></section>
<section class="section"><div class="wrap"><h2>Requirements</h2><div class="compare"><article class="card"><h3>Supported systems</h3><ul><li>macOS with Docker Desktop</li><li>Windows 11 with Docker Desktop and WSL 2</li><li>Linux with Docker Engine and Compose v2</li></ul><p class="muted">x86-64 is the primary target. Apple Silicon and ARM64 image/model compatibility should be confirmed for each release.</p></article><article class="card"><h3>Recommended laptop</h3><ul><li>Docker Desktop or Docker Engine with Compose v2</li><li>At least 8 GB RAM; 16 GB recommended for larger files</li><li>4 CPU cores and 10 GB free disk space recommended</li><li>Internet for the initial Docker image and model downloads</li></ul></article></div></div></section>
<section class="section"><div class="wrap"><div class="callout"><h2>Privacy when connecting an AI assistant</h2><p class="muted">Your documents and embeddings stay on your computer. If you connect ChatGPT, Claude, or another external LLM, Acadmess sends the retrieved passages for your query to that provider. Remote access is off by default; an optional tunnel exposes only the MCP and required OAuth paths, never the dashboard or database.</p></div></div></section>

<footer class="wrap footer">Acadmess Local is a self-managed deployment of the Acadmess source code. Review setup, backup, restore, update, and reset instructions in the <a href="https://github.com/VishalDhariwal/AcadMess/blob/main/docs/LOCAL_EDITION.md">Local Edition guide</a>.</footer></body></html>"""
    )


@router.get("/local/get-started", response_class=HTMLResponse)
def local_get_started(request: Request) -> RedirectResponse:
    """Send old local onboarding links directly to the personal workspace."""
    _require_local(request)
    return RedirectResponse(url="/app", status_code=302)


