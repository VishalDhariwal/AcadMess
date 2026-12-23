"""Public marketing routes, intentionally independent from portal data."""

# Long lines inside the HTML and JavaScript templates are more readable as markup.
# ruff: noqa: E501

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from acadmess.api.ui.icons import (
    brand_logo_data_uri,
    icon_arrow_right,
    icon_book,
    icon_brand_logo,
    icon_building,
    icon_check_circle,
    icon_file,
    icon_github,
    icon_layers,
    icon_link,
    icon_message_square,
    icon_sparkles,
    svg,
)
from acadmess.api.ui.landing_styles import LANDING_STYLES

router = APIRouter(tags=["landing"])

GITHUB_REPO = "https://github.com/VishalDhariwal/AcadMess"
GITHUB_RELEASES = f"{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_API = "https://api.github.com/repos/VishalDhariwal/AcadMess/releases/latest"
GITHUB_ISSUES = f"{GITHUB_REPO}/issues"
GITHUB_NEW_ISSUE = f"{GITHUB_ISSUES}/new"
GITHUB_CONTRIBUTING = f"{GITHUB_REPO}/blob/main/CONTRIBUTING.md"
DOCKER_DESKTOP_URL = "https://www.docker.com/products/docker-desktop/"


def _render_navbar(_is_authenticated: bool = False, *, public_site: bool = False) -> str:
    nav_items = [
        ("product", "Product"),
        ("how-it-works", "How it works"),
        ("for-learners", "Library"),
        ("about", "About"),
        ("contribute", "Contribute"),
        ("contact", "Contact"),
    ]
    if public_site:
        nav_items.insert(1, ("download", "Download"))
    links = "".join(
        f'<li><a href="#{anchor}">{label}</a></li>'
        for anchor, label in nav_items
    )
    cta_href = "#download" if public_site else "/app"
    cta_label = "Download" if public_site else "Get Started"
    actions = f'<a class="lp-button" href="{cta_href}">{cta_label}{icon_arrow_right()}</a>'
    return f"""
<header class="lp-header" id="lp-header">
  <nav class="lp-nav lp-wrap" aria-label="Main navigation">
    <a class="lp-brand" href="/" aria-label="Acadmess home">
      <span class="lp-brand-mark">{icon_brand_logo(30)}</span><span>Acadmess</span>
    </a>
    <button class="lp-mobile-toggle" type="button" aria-label="Open navigation menu"
      aria-expanded="false" aria-controls="lp-navigation" id="lp-menu-toggle">
      <span class="lp-menu-icon">{svg('<line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>')}</span>
    </button>
    <ul class="lp-links" id="lp-navigation">{links}</ul>
    <div class="lp-auth-links">{actions}</div>
  </nav>
</header>"""


def _render_hero(_is_authenticated: bool = False, *, public_site: bool = False) -> str:
    primary = (
        f'<a class="lp-button" href="#download" id="hero-download-btn">Download App{icon_arrow_right()}</a>'
        if public_site
        else f'<a class="lp-button" href="/app">Get Started{icon_arrow_right()}</a>'
    )
    compatibility = "".join(
        f'<span class="lp-compat-item">{icon_check_circle(14)}{label}</span>'
        for label in ("Works with ChatGPT", "Works with Claude", "MCP Compatible")
    )
    return f"""
<main id="main-content">
  <section class="lp-hero" id="product" aria-labelledby="hero-title">
    <div class="lp-wrap lp-hero-grid">
      <div class="lp-hero-copy" data-reveal-group>
        <span class="lp-badge" data-reveal>{icon_sparkles()} Academic Knowledge Engine</span>
        <h1 id="hero-title" data-reveal>Your study materials.<br>Every AI.<br><span>One knowledge base.</span></h1>
        <p data-reveal>Keep your course materials in one structured knowledge base, then connect the AI tools you already use to the exact slides, notes, and sources behind an answer.</p>
        <div class="lp-hero-actions" data-reveal>{primary}<a class="lp-button lp-button-quiet" href="#how-it-works">See How It Works</a></div>
        <div class="lp-compat" data-reveal><span class="lp-compat-label">Connect your study library to</span>{compatibility}</div>
      </div>
      <div class="lp-hero-art" data-reveal="from-right" aria-label="Acadmess workspace and source retrieval preview">
        <span class="lp-orb lp-orb-one"></span><span class="lp-orb lp-orb-two"></span>
        <div class="lp-floating-note lp-float-upload">{icon_file()} Your course materials, organized</div>
        <div class="lp-workspace-preview">
          <aside class="lp-preview-sidebar" aria-label="Workspace preview navigation">
            <div class="lp-mini-brand"><span class="lp-mini-mark">{icon_brand_logo(18)}</span>Acadmess</div>
            <div class="lp-side-label">Workspace</div>
            <div class="lp-side-item active">{icon_layers(13)} Subjects</div>
            <div class="lp-side-item">{icon_file(13)} Materials</div>
            <div class="lp-side-item">{icon_link(13)} Connect AI</div>
            <div class="lp-side-label">Study library</div>
            <div class="lp-side-item">{icon_book(13)} CSET334</div>
            <div class="lp-side-item">{icon_book(13)} CSET335</div>
          </aside>
          <div class="lp-preview-main">
            <div class="lp-preview-top"><span class="lp-preview-crumb">Personal Workspace &rsaquo; Subjects</span><span class="lp-preview-avatar">A</span></div>
            <div class="lp-preview-heading">Your subjects</div>
            <div class="lp-preview-sub">Course materials, ready when you need them.</div>
            <div class="lp-subject-grid">
              <article class="lp-subject-card"><div class="lp-subject-code"><span>CSET334</span><span>ACTIVE</span></div><strong>Operating Systems</strong><div class="lp-subject-meta">Lecture slides &amp; notes</div></article>
              <article class="lp-subject-card"><div class="lp-subject-code"><span>CSET335</span><span>ACTIVE</span></div><strong>Computer Networks</strong><div class="lp-subject-meta">Lecture slides &amp; notes</div></article>
            </div>
            <div class="lp-tool-card">
              <div class="lp-tool-head">{icon_sparkles(14)} Retrieved for your AI tool</div>
              <div class="lp-tool-query">Context from your course materials</div>
              <div class="lp-tool-result"><div class="lp-result-page">SLIDE 12</div><div class="lp-result-copy"><strong>CSET334 · Process Scheduling</strong>Exact source context, with the course and slide reference attached.</div></div>
            </div>
          </div>
        </div>
        <div class="lp-floating-note lp-float-citation">{icon_check_circle()} Course and slide provenance included</div>
      </div>
    </div>
  </section>
"""


def _render_problem() -> str:
    pain_points = (
        (
            "01",
            "Scattered PDFs and slides",
            "Course material lives across folders, drives, and downloads.",
        ),
        (
            "02",
            "The same uploads, again",
            "You keep reattaching the same files whenever you switch AI tools.",
        ),
        (
            "03",
            "AI misses your syllabus",
            "General answers can miss the structure and language of your course.",
        ),
        (
            "04",
            "Details are hard to find",
            "Finding the right lecture, slide, table, or note takes time.",
        ),
    )
    cards = "".join(
        f'<article class="lp-pain-card" data-reveal="{("from-left" if int(number) % 2 else "from-right")}">'
        f'<span class="lp-pain-num">{number}</span>'
        f"<h3>{title}</h3><p>{description}</p></article>"
        for number, title, description in pain_points
    )
    return f"""
  <section class="lp-section lp-band" aria-labelledby="problem-title">
    <div class="lp-wrap lp-problem-grid">
      <div class="lp-sticky-copy" data-reveal-group><span class="lp-kicker">The everyday friction</span>
        <h2 id="problem-title" data-reveal>Studying with scattered materials is hard.</h2>
        <p data-reveal>Your classes have their own structure and context. Your study tools should be able to use it.</p>
      </div>
      <div><div class="lp-pain-grid" data-reveal-group>{cards}</div>
        <div class="lp-converge" data-reveal><span class="lp-converge-icon">{icon_layers()}</span>
          <div><strong>One centralized academic knowledge layer</strong>
          <small>Organized once. Available to the AI tools you choose.</small></div>
        </div>
      </div>
    </div>
  </section>"""


def _render_stage_visual(stage: int) -> str:
    if stage == 1:
        rows = "".join(
            f'<div class="lp-file-row"><span class="lp-file-type {kind}">{ext}</span>'
            f"<span><strong>{name}</strong><small>{meta}</small></span>"
            f'<span class="lp-file-status">{status}</span></div>'
            for kind, ext, name, meta, status in (
                ("", "PDF", "week-01-notes.pdf", "PDF · 2.4 MB", "Queued"),
                ("ppt", "PPT", "lecture-03.pptx", "PPTX · 8.1 MB", "Queued"),
                ("doc", "DOC", "reading-guide.docx", "DOCX · 430 KB", "Queued"),
            )
        )
        content = f"""<div class="lp-upload-demo"><div class="lp-dropzone"><span class="lp-drop-icon">{icon_file()}</span>
          <strong>Drop course files to add them</strong><small>Upload PDF, PowerPoint, and Word documents</small></div>{rows}</div>"""
    elif stage == 2:
        content = f"""<div class="lp-tree-demo"><div class="lp-tree-title">Course structure</div>
          <div class="lp-tree-row">{icon_building()} CSET334 · Operating Systems<span class="lp-tree-tag">Subject</span></div>
          <div class="lp-tree-row indent">{icon_layers()} Unit 02 · Process Management<span class="lp-tree-tag">Unit</span></div>
          <div class="lp-tree-row deep">{icon_file()} Lecture 04 · Scheduling<span class="lp-tree-tag">Lecture</span></div>
          <div class="lp-tree-row deep">{icon_file()} Slide 12 · Scheduling criteria<span class="lp-tree-tag">Slide</span></div>
          <div class="lp-tree-row deep">{icon_file()} Tables &amp; speaker notes<span class="lp-tree-tag">Content</span></div></div>"""
    else:
        content = f"""<div class="lp-connect-demo"><div class="lp-tree-title">Connect an MCP client</div>
          <div class="lp-connect-url">https://your-acadmess-host/mcp/</div>
          <div class="lp-connect-apps"><div class="lp-connect-app">ChatGPT</div><div class="lp-connect-app">Claude</div></div>
          <div class="lp-connected"><strong>{icon_check_circle(14)} Connected · Structured context available</strong>
          <span>CSET334 · Process Management · Slide 12<br>Source references travel with retrieved material.</span></div></div>"""
    return f'<div class="lp-demo-window"><div class="lp-demo-bar"><i class="lp-demo-dot"></i><i class="lp-demo-dot"></i><i class="lp-demo-dot"></i><span class="lp-demo-title">Acadmess workspace</span></div>{content}</div>'


def _render_how_it_works() -> str:
    stages = (
        (
            "Upload",
            "Bring your course materials together",
            "Add a batch of lecture PDFs, PowerPoint slides, and Word documents. Acadmess extracts their content and prepares them for your library.",
            (
                "PDF, PPTX, and DOCX batch uploads",
                "Draft queue preview before publishing",
                "Slide images and notes stay with their source",
            ),
        ),
        (
            "Organize",
            "Keep the structure of your course",
            "Arrange material around the way you study: subject, unit, lecture, and the page or slide where a detail appears.",
            (
                "Build a clear subject and unit tree",
                "Keep pages, slides, tables, and speaker notes",
                "Preserve document versions and source context",
            ),
        ),
        (
            "Connect",
            "Use the AI tools you already know",
            "Connect compatible clients through MCP so they can retrieve relevant course context with references to its source.",
            (
                "Connect ChatGPT, Claude, and other MCP clients",
                "Use local STDIO or OAuth 2.1 Streamable HTTP",
                "Keep retrieved material tied to its source",
            ),
        ),
    )
    tabs: list[str] = []
    copy_panels: list[str] = []
    visual_panels: list[str] = []
    for idx, (title, heading, description, bullets) in enumerate(stages, start=1):
        active = " active" if idx == 1 else ""
        tabs.append(
            f'<button type="button" class="lp-step-tab{active}" data-reveal data-stage="{idx - 1}" '
            f'aria-pressed="{str(idx == 1).lower()}" '
            'aria-controls="lp-step-copy-stack lp-stage-panel">'
            f'<span class="lp-step-tab-number">0{idx}</span><span class="lp-step-tab-label">{title}'
            f"<small>{('Add materials', 'Build course context', 'Use your connected AI')[idx - 1]}</small>"
            "</span></button>"
        )
        bullet_html = "".join(
            f"<li>{icon_check_circle(15)}<span>{bullet}</span></li>" for bullet in bullets
        )
        copy_panels.append(
            f'<article class="lp-step-copy-panel" data-copy-panel="{idx - 1}">'
            f'<span class="lp-stage-step">Step 0{idx}</span><h3>{heading}</h3>'
            f'<p>{description}</p><ul class="lp-stage-list">{bullet_html}</ul></article>'
        )
        visual_panels.append(
            f'<div class="lp-stage-panel" data-panel="{idx - 1}">'
            f'<div class="lp-stage-visual">{_render_stage_visual(idx)}</div></div>'
        )
    return f"""
  <section class="lp-section" id="how-it-works" aria-labelledby="how-title">
    <div class="lp-how-scroll lp-timeline" id="lp-timeline">
      <div class="lp-how-sticky">
        <div class="lp-wrap lp-story-layout">
          <div class="lp-story-sidebar">
            <div class="lp-how-head" data-reveal-group><div><span class="lp-kicker">A simple study workflow</span>
              <h2 id="how-title" data-reveal>From course files to useful context.</h2>
              <p class="lp-section-intro" data-reveal>Set up your academic library once. Keep it organized, then connect the tools that help you study.</p>
            </div></div>
            <div class="lp-step-tabs" role="group" aria-label="How Acadmess works" data-reveal-group>
              <span class="lp-step-track" aria-hidden="true"><span class="lp-step-progress" id="lp-step-progress"></span></span>
              {"".join(tabs)}
            </div>
            <div class="lp-step-copy-stack" id="lp-step-copy-stack" aria-live="polite">{"".join(copy_panels)}</div>
          </div>
          <div class="lp-stage" id="lp-stage-panel" aria-live="polite" data-reveal>{"".join(visual_panels)}</div>
        </div>
      </div>
    </div>
  </section>"""


def _render_capabilities() -> str:
    items = (
        (
            "Document Intelligence",
            "Turn PDFs, slides, notebooks, and images into structured course material.",
            """<div class="lp-cap-doc-flow"><div class="lp-cap-file-stack">
              <span class="lp-cap-file pdf">PDF <small>Lecture 04</small></span>
              <span class="lp-cap-file ppt">PPT <small>Week 4 slides</small></span>
              <span class="lp-cap-file doc">DOC <small>Speaker notes</small></span>
              <span class="lp-cap-file nb">NB <small>Jupyter notebook</small></span>
              <span class="lp-cap-file img">IMG <small>Diagram / notes</small></span>
            </div><span class="lp-cap-flow-arrow" aria-hidden="true">→</span>
            <div class="lp-cap-structured"><span class="lp-cap-demo-label">COURSE CONTENT</span>
              <strong>Process Management</strong><span class="lp-cap-demo-line long"></span>
              <span class="lp-cap-demo-line"></span><span class="lp-cap-demo-line short"></span>
              <span class="lp-cap-page-tag">Pages · Slides · Notes</span></div></div>""",
        ),
        (
            "Academic Knowledge Retrieval",
            "Find relevant passages across lectures and course documents.",
            """<div class="lp-cap-search-demo"><div class="lp-cap-searchbar"><span class="lp-cap-search-icon" aria-hidden="true"></span>
              <span>How does process scheduling work?</span><kbd>⌕</kbd></div>
              <div class="lp-cap-search-result"><span class="lp-cap-demo-label">RELEVANT LECTURE PASSAGE</span>
                <strong>Process Management · Lecture 04</strong>
                <p>“The scheduler selects a process from the ready queue…”</p>
                <span class="lp-cap-result-meta">Unit 3 <i>•</i> Page 12 <b>High relevance</b></span></div></div>""",
        ),
        (
            "Source References",
            "Trace retrieved information back to its original page or slide.",
            """<div class="lp-cap-citation-demo"><div class="lp-cap-excerpt"><span class="lp-cap-demo-label">RETRIEVED EXCERPT</span>
              <p>“A process moves from ready to running when selected by the CPU scheduler.”</p>
              <span class="lp-cap-citation-pill">Course context attached</span></div>
              <span class="lp-cap-citation-link" aria-hidden="true"><i></i><i></i><i></i></span>
              <div class="lp-cap-source-page"><span class="lp-cap-source-type">SLIDE 12</span>
                <strong>Lecture 04</strong><span class="lp-cap-demo-line"></span><span class="lp-cap-demo-line short"></span>
                <span class="lp-cap-source-mark">Process states</span></div></div>""",
        ),
        (
            "MCP Integration",
            "Connect ChatGPT, Claude, and other compatible MCP clients to course context.",
            """<div class="lp-cap-mcp-demo"><div class="lp-cap-mcp-core"><span class="lp-cap-mcp-mark">A</span>
              <strong>Acadmess</strong><small>Course context</small></div>
              <span class="lp-cap-mcp-branch" aria-hidden="true"><i></i><i></i></span>
              <div class="lp-cap-mcp-clients"><span class="lp-cap-client chatgpt"><b aria-hidden="true">✳</b> ChatGPT</span>
                <span class="lp-cap-client claude"><b aria-hidden="true">✳</b> Claude</span>
              </div><span class="lp-cap-mcp-label">MCP connection</span></div>""",
        ),
        (
            "Private Library",
            "Keep your subjects, lecture units, and versions organized in one place.",
            """<div class="lp-cap-workspace-demo"><div class="lp-cap-library personal"><span class="lp-cap-demo-label">PERSONAL</span>
              <strong>My study library</strong><span class="lp-cap-library-row"><i></i>Lecture notes</span>
              <span class="lp-cap-library-row"><i></i>Saved readings</span></div>
              <span class="lp-cap-library-divider" aria-hidden="true"></span>
              <div class="lp-cap-library personal"><span class="lp-cap-demo-label">SUBJECTS</span>
                <strong>CSET334 · Operating Systems</strong><span class="lp-cap-library-row"><i></i>Process Management</span>
                <span class="lp-cap-library-row"><i></i>Indexed &amp; searchable</span></div></div>""",
        ),
    )
    options = "".join(
        f'<button class="lp-cap-option{" active" if index == 0 else ""}" id="lp-cap-tab-{index}" '
        f'type="button" aria-controls="lp-cap-panel-{index}" data-cap-index="{index}">'
        f'<span class="lp-cap-option-number">0{index + 1}</span><span class="lp-cap-option-copy">'
        f"<strong>{title}</strong><small>{description}</small></span></button>"
        for index, (title, description, _) in enumerate(items)
    )
    panels = "".join(
        f'<section class="lp-cap-panel{" is-active" if index == 0 else ""}" id="lp-cap-panel-{index}" '
        f'data-cap-panel="{index}"><div class="lp-cap-panel-copy"><h3>{title}</h3><p>{description}</p></div>'
        f'<div class="lp-cap-visual-stage" aria-hidden="true">'
        f'<div class="lp-cap-demo lp-cap-demo-{index + 1}">{demonstration}</div></div></section>'
        for index, (title, description, demonstration) in enumerate(items)
    )
    return f"""
  <section class="lp-section lp-band" aria-labelledby="capabilities-title">
    <div class="lp-wrap lp-cap-layout">
      <div class="lp-cap-intro" data-reveal-group><span class="lp-kicker">Built for real course material</span>
        <h2 id="capabilities-title" data-reveal>A careful foundation for academic context.</h2>
        <p data-reveal>Organize course materials into useful context, then bring the relevant sources to the AI tools you use.</p>
      </div>
      <div class="lp-cap-experience">
        <div class="lp-cap-selector" role="group" aria-label="Acadmess capabilities">
          {options}
        </div>
        <div class="lp-cap-stage">{panels}</div>
      </div>
    </div>
  </section>"""


def _render_for_whom() -> str:
    return f"""
  <section class="lp-section" id="for-learners" aria-labelledby="audience-title">
    <div class="lp-wrap"><span class="lp-kicker">Made for the way you learn</span>
      <h2 id="audience-title" data-reveal>A private home for your academic library.</h2>
      <p class="lp-section-intro" data-reveal>Organize your course materials once, then connect any MCP-compatible AI assistant.</p>
      <div class="lp-audience-grid">
        <article class="lp-audience-card" data-reveal="from-left"><span class="lp-cap-icon">{icon_book()}</span>
          <h3>Your Personal Study Library</h3>
          <p>Everything stays in your local installation, structured by subject and lecture unit.</p>
          <ul class="lp-audience-list"><li>{icon_check_circle(16)}<span>Private local library &amp; hybrid search index</span></li>
            <li>{icon_check_circle(16)}<span>Upload PDFs, PowerPoints, Word docs, .ipynb, and images</span></li>
            <li>{icon_check_circle(16)}<span>Connect ChatGPT or Claude via MCP</span></li></ul>
          <a class="lp-button" href="/app">Open Library {icon_arrow_right()}</a>
        </article>
        <article class="lp-audience-card" data-reveal="from-right"><span class="lp-cap-icon">{icon_sparkles()}</span>
          <h3>Quick Upload (No Setup)</h3>
          <p>Drop a single research paper, report, Jupyter notebook, or image and ask questions right away.</p>
          <ul class="lp-audience-list"><li>{icon_check_circle(16)}<span>Upload &rarr; Process &rarr; Ask questions in seconds</span></li>
            <li>{icon_check_circle(16)}<span>No subjects, no vector store, no setup required</span></li>
            <li>{icon_check_circle(16)}<span>Direct-read &amp; visual inspection in ChatGPT or Claude</span></li></ul>
          <a class="lp-button" href="/ui/quick">Try Quick Upload {icon_arrow_right()}</a>
        </article>
      </div>
    </div>
  </section>"""


def _render_about() -> str:
    return f"""
  <section class="lp-section lp-band" id="about" aria-labelledby="about-title">
    <div class="lp-wrap lp-about-grid">
      <div class="lp-about-illustration" data-reveal aria-hidden="true">
        <span class="lp-about-glow"></span>
        <div class="lp-paper back"><div class="lp-paper-top">{icon_file(15)} Lecture notes</div><div class="lp-paper-title">Course overview</div><div class="lp-paper-line"></div><div class="lp-paper-line short"></div><div class="lp-paper-highlight"></div><div class="lp-paper-line"></div><div class="lp-paper-line short"></div></div>
        <div class="lp-paper front"><div class="lp-paper-top">{icon_book(15)} Study library</div><div class="lp-paper-title">Academic knowledge</div><div class="lp-paper-line"></div><div class="lp-paper-line short"></div><div class="lp-paper-highlight"></div><div class="lp-paper-line"></div><div class="lp-paper-line short"></div></div>
        <span class="lp-orbit-tag top">{icon_sparkles()} AI, with your course context</span>
        <span class="lp-orbit-tag bottom">{icon_check_circle()} Your sources stay visible</span>
      </div>
      <div class="lp-about-copy" data-reveal-group><span class="lp-kicker">Why Acadmess</span>
        <h2 id="about-title" data-reveal>Making academic knowledge more accessible to AI.</h2>
        <p class="lp-about-mission" data-reveal>Acadmess helps organize academic materials into a structured knowledge base that external AI tools can use with relevant course context and source references.</p>
        <p data-reveal>Keep the study tools you prefer. Acadmess gives them a clearer way to work with the materials, structure, and references that belong to your courses.</p>
      </div>
    </div>
  </section>"""


def _render_contribute_and_contact() -> str:
    return f"""
  <section class="lp-section" id="contribute" aria-labelledby="contribute-title">
    <div class="lp-wrap">
      <div class="lp-split-grid">
        <article class="lp-open-card" data-reveal="from-left"><span class="lp-kicker">Open source</span>
          <h2 id="contribute-title">Help make Acadmess better.</h2>
          <p>Found a bug or have an idea to improve Acadmess? Open an issue on GitHub. Contributions and feedback are welcome.</p>
          <div class="lp-action-links">
            <a class="lp-action-link" href="{GITHUB_REPO}" target="_blank" rel="noopener noreferrer">{icon_github(16)} View GitHub Repository</a>
            <a class="lp-action-link" href="{GITHUB_NEW_ISSUE}" target="_blank" rel="noopener noreferrer">{icon_message_square(16)} Report a Bug</a>
            <a class="lp-action-link" href="{GITHUB_NEW_ISSUE}" target="_blank" rel="noopener noreferrer">{icon_sparkles(16)} Request a Feature</a>
            <a class="lp-action-link" href="{GITHUB_CONTRIBUTING}" target="_blank" rel="noopener noreferrer">{icon_book(16)} Contributing Guide</a>
          </div>
        </article>
        <article class="lp-contact-card" data-reveal="from-right"><span class="lp-kicker">Community</span>
          <h2>Questions or feature ideas?</h2>
          <p>Explore the roadmap, open a discussion, or track releases directly on GitHub.</p>
          <div class="lp-contact-links">
            <a href="{GITHUB_ISSUES}" target="_blank" rel="noopener noreferrer"><span>GitHub Issues &amp; Discussions</span>{icon_arrow_right()}</a>
            <a href="{GITHUB_REPO}" target="_blank" rel="noopener noreferrer"><span>Explore AcadMess Repository</span>{icon_arrow_right()}</a>
          </div>
        </article>
      </div>

      <article class="lp-author-hero" id="contact" data-reveal>
        <div class="lp-author-hero-copy">
          <span class="lp-kicker">Built by Vishal Dhariwal</span>
          <h2>Let&rsquo;s connect &amp; build together.</h2>
          <p>Questions, feedback, or collaborations? Reach out on LinkedIn or GitHub and connect with me directly.</p>
        </div>
        <div class="lp-author-actions">
          <a class="lp-button" href="https://www.linkedin.com/in/vishal-dhariwal" target="_blank" rel="noopener noreferrer">Connect on LinkedIn {icon_arrow_right()}</a>
          <a class="lp-button secondary" href="https://github.com/VishalDhariwal" target="_blank" rel="noopener noreferrer">{icon_github(16)} GitHub (@VishalDhariwal)</a>
        </div>
      </article>
    </div>
  </section>"""


def _render_download_section() -> str:
    return f"""
  <section class="lp-section lp-band" id="download" aria-labelledby="download-title">
    <div class="lp-wrap">
      <div class="lp-section-head" data-reveal>
        <span class="lp-kicker">Desktop App &middot; Free &amp; Open Source</span>
        <h2 id="download-title">Download AcadMess.</h2>
        <p>Runs privately on your computer. Lightweight setup with optional extras in Settings.</p>
      </div>
      <div class="lp-download-grid">
        <article class="lp-download-card" id="dl-card-mac" data-reveal="from-left">
          <div class="lp-download-card-top">
            <h3>macOS</h3>
            <span class="lp-download-pill" id="dl-badge-mac">macOS 12+</span>
          </div>
          <p>Desktop app for Apple Silicon and Intel Macs.</p>
          <div class="lp-download-actions">
            <a class="lp-button" id="dl-btn-mac-arm" href="{GITHUB_REPO}/releases" target="_blank" rel="noopener noreferrer">Download for Mac{icon_arrow_right()}</a>
            <a class="lp-button lp-button-quiet" id="dl-btn-mac-intel" href="{GITHUB_REPO}/releases" target="_blank" rel="noopener noreferrer">Intel Mac (.dmg)</a>
          </div>
          <p class="lp-download-tip">
            <strong>First launch:</strong> Open once, then allow in <strong>System Settings &rarr; Privacy &amp; Security &rarr; Open Anyway</strong>.
          </p>
        </article>
        <article class="lp-download-card" id="dl-card-win" data-reveal="from-right">
          <div class="lp-download-card-top">
            <h3>Windows</h3>
            <span class="lp-download-pill" id="dl-badge-win">Windows 10 / 11</span>
          </div>
          <p>Desktop installer for Windows PCs.</p>
          <div class="lp-download-actions">
            <a class="lp-button" id="dl-btn-win" href="{GITHUB_REPO}/releases" target="_blank" rel="noopener noreferrer">Download for Windows{icon_arrow_right()}</a>
          </div>
          <p class="lp-download-tip">
            <strong>First launch:</strong> Click <strong>More info &rarr; Run anyway</strong> if Windows SmartScreen appears.
          </p>
        </article>
      </div>
      <div class="lp-download-meta" data-reveal>
        <span>Requires <a href="{DOCKER_DESKTOP_URL}" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">Docker Desktop</a> &middot; 4 GB+ RAM</span>
        <span id="dl-release-meta"><a id="dl-btn-cli" href="{GITHUB_RELEASES}" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">CLI Bundle (.zip)</a> &middot; <a href="{GITHUB_REPO}/releases" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">All Releases</a></span>
      </div>
    </div>
  </section>"""


def _render_final_cta(_is_authenticated: bool = False, *, public_site: bool = False) -> str:
    cta_href = "#download" if public_site else "/app"
    cta_label = "Download AcadMess" if public_site else "Get Started"
    return f"""
  <section class="lp-final-cta lp-band" aria-labelledby="final-cta-title">
    <div class="lp-wrap"><div class="lp-cta-box" data-reveal><div class="lp-cta-copy">
      <h2 id="final-cta-title">Give your academic knowledge a home.</h2>
      <p>Organize your materials and bring the context to the AI tools you use.</p>
    </div><a class="lp-button" href="{cta_href}">{cta_label} {icon_arrow_right()}</a></div></div>
  </section>"""


def _render_footer(*, public_site: bool = False) -> str:
    workspace_links = (
        (
            ("Download for macOS", "#download"),
            ("Download for Windows", "#download"),
            ("All Releases", GITHUB_RELEASES),
        )
        if public_site
        else (
            ("Get Started", "/app"),
            ("Quick Upload", "/ui/quick"),
            ("Connect AI", "/ui/connect"),
        )
    )
    groups = (
        (
            "Product",
            (
                ("Features", "#product"),
                ("How it works", "#how-it-works"),
                ("Library", "#for-learners"),
            ),
        ),
        (
            "Resources",
            (
                ("About Acadmess", "#about"),
                ("Contact", "#contact"),
                ("GitHub Issues", GITHUB_ISSUES),
            ),
        ),
        (
            "Get AcadMess" if public_site else "Workspace",
            workspace_links,
        ),
        (
            "Open Source",
            (
                ("Repository", GITHUB_REPO),
                ("Report a Bug", GITHUB_NEW_ISSUE),
                ("Contributing Guide", GITHUB_CONTRIBUTING),
            ),
        ),
    )
    columns = "".join(
        f'<div class="lp-footer-col"><h3>{heading}</h3><ul>'
        + "".join(f'<li><a href="{href}">{label}</a></li>' for label, href in links)
        + "</ul></div>"
        for heading, links in groups
    )
    return f"""
  </main>
  <footer class="lp-footer"><div class="lp-wrap">
    <div class="lp-footer-top"><div class="lp-footer-brand"><a class="lp-brand" href="/">
      <span class="lp-brand-mark">{icon_brand_logo(30)}</span><span>Acadmess</span></a>
      <p>Your academic materials, organized for the AI tools you use.</p></div>{columns}
    </div><div class="lp-footer-bottom"><span>&copy; Acadmess. Open source academic knowledge tools.</span>
      <a href="{GITHUB_REPO}" target="_blank" rel="noopener noreferrer">{icon_github(15)} GitHub</a>
    </div>
  </div></footer>"""


_LANDING_SCRIPT = r"""
(() => {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const menuButton = document.getElementById('lp-menu-toggle');
  const nav = document.getElementById('lp-navigation');
  const header = document.getElementById('lp-header');
  const pageProgress = document.getElementById('lp-page-progress');
  const hero = document.querySelector('.lp-hero');
  const heroArt = document.querySelector('.lp-hero-art');
  const aboutIllustration = document.querySelector('.lp-about-illustration');
  const timeline = document.getElementById('lp-timeline');
  const capSelector = document.querySelector('.lp-cap-selector');
  const capOptions = Array.from(document.querySelectorAll('.lp-cap-option'));
  const capPanels = Array.from(document.querySelectorAll('.lp-cap-panel'));
  const tabs = Array.from(document.querySelectorAll('.lp-step-tab'));
  const copyPanels = Array.from(document.querySelectorAll('.lp-step-copy-panel'));
  const visualPanels = Array.from(document.querySelectorAll('.lp-stage-panel'));
  const panels = [...copyPanels, ...visualPanels];
  const stageProgress = document.getElementById('lp-step-progress');
  const canPinStory = window.matchMedia('(min-width: 861px) and (min-height: 720px)');

  const syncStoryModes = () => {
    const enabled = !reduceMotion && canPinStory.matches && 'IntersectionObserver' in window;
    document.body.classList.toggle('lp-scroll-stories', enabled);
  };
  syncStoryModes();

  const selectCapability = (index) => {
    capOptions.forEach((option, optionIndex) => {
      const active = optionIndex === index;
      option.classList.toggle('active', active);
      option.setAttribute('aria-selected', String(active));
      option.tabIndex = active ? 0 : -1;
    });
    capPanels.forEach((panel, panelIndex) => {
      const active = panelIndex === index;
      panel.hidden = !active;
      panel.inert = !active;
      panel.setAttribute('aria-hidden', String(!active));
      panel.setAttribute('role', 'tabpanel');
      panel.setAttribute('aria-labelledby', capOptions[panelIndex].id);
      panel.tabIndex = active ? 0 : -1;
      panel.classList.toggle('is-active', active);
    });
  };
  if (capSelector && capOptions.length && capOptions.length === capPanels.length) {
    document.body.classList.add('lp-cap-selector-enabled');
    capSelector.setAttribute('role', 'tablist');
    capSelector.setAttribute('aria-orientation', 'vertical');
    capOptions.forEach((option) => option.setAttribute('role', 'tab'));
    selectCapability(0);
    capOptions.forEach((option, index) => option.addEventListener('click', () => selectCapability(index)));
    capSelector.addEventListener('keydown', (event) => {
      const currentIndex = capOptions.indexOf(document.activeElement);
      if (currentIndex < 0) return;
      let nextIndex = currentIndex;
      if (event.key === 'ArrowDown' || event.key === 'ArrowRight') nextIndex = (currentIndex + 1) % capOptions.length;
      else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') nextIndex = (currentIndex - 1 + capOptions.length) % capOptions.length;
      else if (event.key === 'Home') nextIndex = 0;
      else if (event.key === 'End') nextIndex = capOptions.length - 1;
      else return;
      event.preventDefault();
      selectCapability(nextIndex);
      capOptions[nextIndex].focus();
    });
  }

  if (menuButton && nav) {
    menuButton.addEventListener('click', () => {
      const isOpen = menuButton.getAttribute('aria-expanded') === 'true';
      menuButton.setAttribute('aria-expanded', String(!isOpen));
      menuButton.setAttribute('aria-label', isOpen ? 'Open navigation menu' : 'Close navigation menu');
      nav.classList.toggle('open', !isOpen);
    });
    nav.querySelectorAll('a').forEach((link) => link.addEventListener('click', () => {
      nav.classList.remove('open');
      menuButton.setAttribute('aria-expanded', 'false');
      menuButton.setAttribute('aria-label', 'Open navigation menu');
    }));
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        nav.classList.remove('open');
        menuButton.setAttribute('aria-expanded', 'false');
        menuButton.setAttribute('aria-label', 'Open navigation menu');
        menuButton.focus();
      }
    });
  }

  let manualStage = false;
  let ticking = false;
  const showStage = (index, fromScroll = false) => {
    tabs.forEach((tab, i) => {
      const active = i === index;
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-pressed', String(active));
    });
    panels.forEach((panel) => {
      const panelIndex = Number(panel.dataset.copyPanel ?? panel.dataset.panel);
      const active = panelIndex === index;
      panel.hidden = !active;
      panel.inert = !active;
      panel.setAttribute('aria-hidden', String(!active));
      panel.classList.toggle('is-active', active);
    });
    if (!fromScroll && stageProgress) {
      stageProgress.style.width = `${(index / Math.max(1, tabs.length - 1)) * 100}%`;
    }
  };
  if (timeline && tabs.length && copyPanels.length && visualPanels.length) {
    document.body.classList.add('lp-js-enabled');
    showStage(0, true);
    tabs.forEach((tab, index) => tab.addEventListener('click', () => {
      manualStage = true;
      showStage(index);
    }));
  }

  if (!reduceMotion && 'IntersectionObserver' in window) {
    document.body.classList.add('lp-motion-ready');
    document.querySelectorAll('[data-reveal-group]').forEach((group) => {
      const children = Array.from(group.querySelectorAll('[data-reveal]'))
        .filter((item) => item.closest('[data-reveal-group]') === group);
      children.forEach((item, index) => {
        item.style.setProperty('--reveal-delay', `${Math.min(index, 6) * 85}ms`);
      });
    });
    const revealObserver = new IntersectionObserver((entries, observer) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px 4% 0px' });
    document.querySelectorAll('[data-reveal]').forEach((element) => revealObserver.observe(element));
  }

  const finePointer = window.matchMedia('(min-width: 861px) and (pointer: fine)').matches;
  if (!reduceMotion && finePointer && heroArt) {
    heroArt.addEventListener('pointermove', (event) => {
      const bounds = heroArt.getBoundingClientRect();
      const x = (event.clientX - bounds.left) / bounds.width - 0.5;
      const y = (event.clientY - bounds.top) / bounds.height - 0.5;
      heroArt.style.setProperty('--pointer-x', `${(x * 7).toFixed(1)}px`);
      heroArt.style.setProperty('--pointer-y', `${(y * 7).toFixed(1)}px`);
    });
    heroArt.addEventListener('pointerleave', () => {
      heroArt.style.setProperty('--pointer-x', '0px');
      heroArt.style.setProperty('--pointer-y', '0px');
    });
  }

  const updateFromScroll = () => {
    ticking = false;
    if (header) header.classList.toggle('is-scrolled', window.scrollY > 8);
    if (pageProgress) {
      const scrollRange = document.documentElement.scrollHeight - window.innerHeight;
      const fraction = scrollRange > 0 ? window.scrollY / scrollRange : 0;
      pageProgress.style.transform = `scaleX(${Math.max(0, Math.min(1, fraction))})`;
    }
    if (timeline && tabs.length && panels.length && stageProgress) {
      const rect = timeline.getBoundingClientRect();
      let fraction;
      if (document.body.classList.contains('lp-scroll-stories')) {
        const travel = Math.max(1, timeline.offsetHeight - window.innerHeight);
        fraction = Math.max(0, Math.min(1, (76 - rect.top) / travel));
      } else {
        const travel = Math.max(1, rect.height + window.innerHeight);
        fraction = Math.max(0, Math.min(1, (window.innerHeight - rect.top) / travel));
      }
      stageProgress.style.width = `${fraction * 100}%`;
      if (!manualStage) {
        const index = Math.min(tabs.length - 1, Math.floor(fraction * tabs.length));
        showStage(index, true);
      }
    }
    if (!reduceMotion && hero && heroArt && finePointer) {
      const heroTop = hero.getBoundingClientRect().top;
      const drift = Math.max(-8, Math.min(8, -heroTop * 0.012));
      heroArt.style.setProperty('--scroll-drift', `${drift.toFixed(1)}px`);
      heroArt.style.setProperty('--orb-one-parallax', `${(drift * 0.55).toFixed(1)}px`);
      heroArt.style.setProperty('--orb-two-parallax', `${(drift * -1.15).toFixed(1)}px`);
      heroArt.style.setProperty('--aura-parallax', `${(drift * 0.8).toFixed(1)}px`);
    }
    if (!reduceMotion && aboutIllustration && window.innerWidth > 600) {
      const aboutTop = aboutIllustration.getBoundingClientRect().top;
      const distance = window.innerHeight + aboutIllustration.offsetHeight;
      const progress = Math.max(-1, Math.min(1, (window.innerHeight * 0.5 - aboutTop) / distance));
      aboutIllustration.style.setProperty('--about-parallax', `${(progress * 9).toFixed(1)}px`);
      aboutIllustration.style.setProperty('--paper-back-x', `${(progress * -3).toFixed(1)}px`);
      aboutIllustration.style.setProperty('--paper-back-y', `${(progress * -12).toFixed(1)}px`);
      aboutIllustration.style.setProperty('--paper-front-x', `${(progress * 4).toFixed(1)}px`);
      aboutIllustration.style.setProperty('--paper-front-y', `${(progress * 8).toFixed(1)}px`);
    }
  };
  const onScroll = () => {
    manualStage = false;
    if (!ticking) {
      window.requestAnimationFrame(updateFromScroll);
      ticking = true;
    }
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', () => {
    syncStoryModes();
    onScroll();
  });
  onScroll();

  const navLinks = Array.from(document.querySelectorAll('.lp-links a[href^="#"]'));
  const navTargets = navLinks
    .map((link) => ({ link, el: document.querySelector(link.getAttribute('href')) }))
    .filter((item) => item.el);
  const updateActiveNav = () => {
    if (!navTargets.length) return;
    const scrollPos = window.scrollY + 130;
    let activeLink = navTargets[0].link;
    for (const item of navTargets) {
      if (item.el.offsetTop <= scrollPos) activeLink = item.link;
    }
    navLinks.forEach((link) => link.classList.toggle('is-active', link === activeLink));
  };
  navLinks.forEach((link) => link.addEventListener('click', () => {
    navLinks.forEach((l) => l.classList.toggle('is-active', l === link));
  }));
  window.addEventListener('scroll', updateActiveNav, { passive: true });
  updateActiveNav();

  const dlMacCard = document.getElementById('dl-card-mac');
  const dlWinCard = document.getElementById('dl-card-win');
  if (dlMacCard && dlWinCard) {
    const plat = (navigator.userAgentData?.platform || navigator.platform || navigator.userAgent || '').toLowerCase();
    const isWin = plat.includes('win');
    const isMac = plat.includes('mac') || plat.includes('darwin');
    if (isMac) {
      dlMacCard.classList.add('is-recommended');
      const b = document.getElementById('dl-badge-mac');
      if (b) b.textContent = 'Recommended for your Mac';
    } else if (isWin) {
      dlWinCard.classList.add('is-recommended');
      const b = document.getElementById('dl-badge-win');
      if (b) b.textContent = 'Recommended for Windows';
    }
    fetch('""" + GITHUB_RELEASES_API + """')
      .then((r) => (r.ok ? r.json() : null))
      .then((rel) => {
        if (!rel || !Array.isArray(rel.assets)) return;
        const pick = (fn) => rel.assets.find((a) => a && typeof a.name === 'string' && fn(a.name.toLowerCase()));
        const macArm = pick((n) => n.endsWith('.dmg') && (n.includes('aarch64') || n.includes('arm64')));
        const macIntel = pick((n) => n.endsWith('.dmg') && (n.includes('x64') || n.includes('x86_64')));
        const macAny = macArm || pick((n) => n.endsWith('.dmg'));
        const winExe = pick((n) => n.endsWith('.exe'));
        const cliZip = pick((n) => n.endsWith('.zip'));
        const setHref = (id, asset) => {
          const el = document.getElementById(id);
          if (el && asset && asset.browser_download_url) el.href = asset.browser_download_url;
        };
        setHref('dl-btn-mac-arm', macAny);
        setHref('dl-btn-mac-intel', macIntel || macAny);
        setHref('dl-btn-win', winExe);
        setHref('dl-btn-cli', cliZip);
        const meta = document.getElementById('dl-release-meta');
        if (meta && rel.tag_name && (macAny || winExe)) {
          const cliLink = cliZip && cliZip.browser_download_url ? cliZip.browser_download_url : '""" + GITHUB_RELEASES + """';
          meta.innerHTML = 'Version <strong>' + String(rel.tag_name).replace(/[<>&]/g, '') + '</strong> &middot; <a href="' + cliLink + '" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">CLI Bundle (.zip)</a> &middot; <a href="' + (rel.html_url || '""" + GITHUB_RELEASES + """') + '" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">Release notes</a>';
        }
      })
      .catch(() => {});
  }
})();
"""


def _render_landing_page(is_authenticated: bool, *, public_site: bool = False) -> str:
    download_html = _render_download_section() if public_site else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8" />'
        '<meta name="viewport" content="width=device-width, initial-scale=1" />'
        '<meta name="description" content="Organize your academic materials and connect them to ChatGPT, Claude, and other MCP clients with course context and source references." />'
        '<meta name="theme-color" content="#ffffff" />'
        f'<link rel="icon" type="image/png" href="{brand_logo_data_uri()}" />'
        "<title>Acadmess — Your study materials. Every AI. One knowledge base.</title>"
        f"<style>{LANDING_STYLES}</style></head><body>"
        + _render_navbar(is_authenticated, public_site=public_site)
        + _render_hero(is_authenticated, public_site=public_site)
        + _render_problem()
        + _render_how_it_works()
        + _render_capabilities()
        + _render_for_whom()
        + _render_about()
        + _render_contribute_and_contact()
        + download_html
        + _render_final_cta(is_authenticated, public_site=public_site)
        + _render_footer(public_site=public_site)
        + f"<script>{_LANDING_SCRIPT}</script></body></html>"
    )


def render_public_landing_html() -> str:
    """Render the standalone public landing page with desktop download links for Azure hosting."""
    return _render_landing_page(False, public_site=True)


@router.get("/", response_class=HTMLResponse)
def landing_page(request: Request) -> HTMLResponse:
    """Render the public landing page without resolving portal or workspace data."""
    _ = request
    return HTMLResponse(content=_render_landing_page(False))


@router.get("/ui", include_in_schema=False)
@router.get("/dashboard", include_in_schema=False)
def legacy_dashboard_redirect() -> RedirectResponse:
    return RedirectResponse(url="/app", status_code=302)
