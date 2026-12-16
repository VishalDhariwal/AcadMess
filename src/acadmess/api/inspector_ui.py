"""Server-rendered Faculty Dashboard, Curriculum Planner, Version Manager, and Slide Inspector."""

import html
import json
import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import AdminUiDep
from acadmess.db.models import CourseUnit, Document, Page, SemesterCourse

router = APIRouter(tags=["inspector-ui"])

_BASE_CSS = """
:root {
  --bg: #f4f6fb; --card: #ffffff; --border: #dde3ee;
  --text: #141c2b; --muted: #5a667c; --accent: #2563eb; --accent-dark: #1d4ed8;
  --accent-soft: #eff6ff; --badge: #eef2f7; --ok-bg: #dcfce7; --ok-fg: #166534;
  --warn-bg: #fef3c7; --warn-fg: #92400e; --danger: #dc2626;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5; }
header { background: var(--card); border-bottom: 1px solid var(--border); padding: 14px 24px;
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
header a { color: var(--accent); text-decoration: none; font-weight: 600; }
main { max-width: 1400px; margin: 22px auto; padding: 0 20px 40px; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 16px; }
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px; margin-bottom: 16px; }
.kpi { background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 14px 16px; }
.kpi .val { font-size: 1.55rem; font-weight: 700; line-height: 1.2; }
.kpi .lbl { font-size: 0.8rem; color: var(--muted); font-weight: 600; }
.card { background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 18px; margin-bottom: 16px; }
h1, h2, h3 { margin-top: 0; }
label { display: block; font-size: 0.82rem; font-weight: 600;
  margin: 8px 0 4px; color: var(--muted); }
input, select, textarea { width: 100%; padding: 8px 10px; border: 1px solid var(--border);
  border-radius: 6px; font: inherit; background: #fff; }
input[type="checkbox"] { width: auto; margin-right: 6px; }
button, .btn { display: inline-block; margin-top: 8px; padding: 7px 13px; border: 0;
  border-radius: 6px; background: var(--accent); color: #fff; font-weight: 600;
  font-size: 0.88rem; cursor: pointer; text-decoration: none; }
button:hover, .btn:hover { background: var(--accent-dark); }
button.secondary, .btn.secondary { background: #475569; }
button.ghost, .btn.ghost { background: #f1f5f9; color: var(--text);
  border: 1px solid var(--border); }
button.danger { background: var(--danger); }
button.sm { margin-top: 0; padding: 4px 9px; font-size: 0.78rem; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.76rem;
  font-weight: 600; background: var(--badge); color: var(--text); margin-right: 4px; }
.badge.pub { background: var(--ok-bg); color: var(--ok-fg); }
.badge.draft { background: var(--warn-bg); color: var(--warn-fg); }
.badge.ver { background: var(--accent-soft); color: var(--accent-dark); }
.filter-bar { display: grid; grid-template-columns: 2fr 1fr 1fr 1fr 1fr auto;
  gap: 10px; align-items: end; }
@media (max-width: 980px) { .filter-bar { grid-template-columns: 1fr 1fr; } }
.tabs { display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; }
.tab-btn { margin-top: 0; background: var(--card); color: var(--muted);
  border: 1px solid var(--border); padding: 9px 16px; border-radius: 8px; }
.tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.tab-panel { display: none; }
.tab-panel.active { display: block; }
.slide-split { display: grid; grid-template-columns: 1.05fr 1fr; gap: 20px; align-items: start; }
@media (max-width: 960px) { .slide-split { grid-template-columns: 1fr; } }
.slide-img { width: 100%; border: 1px solid var(--border); border-radius: 8px; background: #fff; }
.crop-img { max-width: 100%; max-height: 220px;
  border: 1px solid var(--border); border-radius: 6px; }
pre { background: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 10px;
  white-space: pre-wrap; word-break: break-word; font-size: 0.88rem; }
table.doc-list { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
table.doc-list th, table.doc-list td { text-align: left; padding: 9px 10px;
  border-bottom: 1px solid var(--border); vertical-align: middle; }
table.doc-list th { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.03em;
  color: var(--muted); }
.actions { display: flex; gap: 6px; flex-wrap: wrap; }
.status-msg { font-size: 0.85rem; color: #059669; margin-left: 8px; }
.hint-box { background: var(--accent-soft); border: 1px solid #bfdbfe; color: #1e40af;
  padding: 9px 12px; border-radius: 8px; font-size: 0.84rem; margin-top: 8px; }
.jump-strip { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px; }
.jump-strip a { padding: 3px 8px; border-radius: 6px; background: var(--badge);
  color: var(--text); text-decoration: none; font-size: 0.78rem; font-weight: 600; }
details summary { cursor: pointer; font-weight: 600; color: var(--accent); }
"""


def _esc(val: object) -> str:
    return html.escape("" if val is None else str(val))


def _is_pub(doc: Document) -> bool:
    raw = getattr(doc, "is_published", None)
    return True if raw is None else bool(raw)


def _ver_num(doc: Document) -> int:
    raw = getattr(doc, "version_number", None)
    return 1 if raw is None else int(raw)


def _layout(title: str, body: str, *, show_logout: bool = False) -> HTMLResponse:
    logout_link = (
        ' &middot; <a href="/admin/logout">Logout</a>' if show_logout else ""
    )
    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{_esc(title)} — Acadmess</title>
  <style>{_BASE_CSS}</style>
</head>
<body>
  <header>
    <div><a href="/">Acadmess</a> &middot; Faculty &amp; Academic Knowledge Portal</div>
    <div><a href="/docs">REST API Docs</a>{logout_link}</div>
  </header>
  <main>{body}</main>
</body>
</html>"""
    return HTMLResponse(content=page)


@router.get("/", response_class=HTMLResponse)
def library_dashboard(container: AdminUiDep) -> HTMLResponse:
    with container.session_provider() as session:
        subjects = container.course_service.list_subjects(session)
        units = list(
            session.scalars(
                select(CourseUnit).order_by(CourseUnit.subject_id, CourseUnit.unit_order)
            ).all()
        )
        offerings = list(
            session.scalars(
                select(SemesterCourse)
                .options(selectinload(SemesterCourse.subject))
                .order_by(
                    SemesterCourse.university,
                    SemesterCourse.program,
                    SemesterCourse.semester,
                )
            ).all()
        )
        docs = list(
            session.scalars(
                select(Document)
                .options(selectinload(Document.subject), selectinload(Document.unit))
                .order_by(Document.created_at.desc(), Document.version_number.desc())
            ).all()
        )

        units_by_subj: dict[uuid.UUID, list[CourseUnit]] = {}
        for u in units:
            units_by_subj.setdefault(u.subject_id, []).append(u)

        docs_by_subj: dict[uuid.UUID, list[Document]] = {}
        for d in docs:
            docs_by_subj.setdefault(d.subject_id, []).append(d)

        offerings_by_subj: dict[uuid.UUID, list[SemesterCourse]] = {}
        for o in offerings:
            offerings_by_subj.setdefault(o.subject_id, []).append(o)

        universities = sorted({s.university or "Default" for s in subjects})
        programs = sorted({o.program for o in offerings})

        published_count = sum(1 for d in docs if _is_pub(d))
        draft_count = len(docs) - published_count

        uni_options = "".join(f'<option value="{_esc(u)}">{_esc(u)}</option>' for u in universities)
        prog_options = "".join(f'<option value="{_esc(p)}">{_esc(p)}</option>' for p in programs)
        sem_options = "".join(f'<option value="{i}">Sem {i}</option>' for i in range(1, 9))
        subj_options = "".join(
            f'<option value="{_esc(s.code)}" data-uni="{_esc(s.university)}" '
            f'data-sid="{s.id}">[{_esc(s.university)}] {_esc(s.code)} — {_esc(s.name)}</option>'
            for s in subjects
        )

        subject_rows = ""
        for s in subjects:
            s_units = units_by_subj.get(s.id, [])
            s_docs = docs_by_subj.get(s.id, [])
            s_offs = offerings_by_subj.get(s.id, [])
            sems_csv = ",".join(str(o.semester) for o in s_offs)
            progs_csv = "|".join(o.program for o in s_offs)
            sem_badges = "".join(
                f"<span class='badge {'ver' if o.is_elective else ''}'>"
                f"{_esc(o.program)} Sem {o.semester} "
                f"{'Elective' if o.is_elective else 'Core'}</span>"
                for o in s_offs
            ) or "<span style='color:var(--muted);font-size:0.82rem;'>Unassigned</span>"
            search_blob = (
                f"{s.university} {s.code} {s.name} {s.term or ''} {progs_csv}"
            ).lower()
            subject_rows += f"""
<tr class="filter-row" data-uni="{_esc(s.university)}" data-progs="{_esc(progs_csv)}"
    data-sems="{_esc(sems_csv)}" data-search="{_esc(search_blob)}">
  <td><span class="badge">{_esc(s.university)}</span></td>
  <td><strong>{_esc(s.code)}</strong></td>
  <td>{_esc(s.name)}</td>
  <td>{_esc(s.term or '—')}</td>
  <td>{sem_badges}</td>
  <td>{len(s_units)}</td>
  <td>{len(s_docs)}</td>
  <td>
    <div class="actions">
      <button type="button" class="sm ghost"
        onclick="quickPickSubject('materials', '{_esc(s.code)}', '{_esc(s.university)}')">
        Upload</button>
      <button type="button" class="sm ghost"
        onclick="quickAddUnit('{_esc(s.code)}', '{_esc(s.university)}')">+ Unit</button>
      <button type="button" class="sm ghost"
        onclick="quickPickSubject('curriculum', '{_esc(s.code)}', '{_esc(s.university)}')">
        Assign Sem</button>
    </div>
  </td>
</tr>"""
        if not subject_rows:
            subject_rows = "<tr><td colspan='8'>No subjects registered yet.</td></tr>"

        offering_rows = ""
        for o in offerings:
            next_elec = "false" if o.is_elective else "true"
            toggle_lbl = "Make Core" if o.is_elective else "Make Elective"
            kind_badge = (
                f"<span class='badge ver'>Elective"
                f"{f' ({_esc(o.elective_group)})' if o.elective_group else ''}</span>"
                if o.is_elective
                else "<span class='badge'>Core</span>"
            )
            search_blob = (
                f"{o.university} {o.program} sem {o.semester} "
                f"{o.subject.code} {o.subject.name} {o.elective_group or ''}"
            ).lower()
            offering_rows += f"""
<tr class="filter-row" data-uni="{_esc(o.university)}" data-progs="{_esc(o.program)}"
    data-sems="{o.semester}" data-search="{_esc(search_blob)}">
  <td><span class="badge">{_esc(o.university)}</span></td>
  <td>{_esc(o.program)}</td>
  <td><strong>Sem {o.semester}</strong></td>
  <td><strong>{_esc(o.subject.code)}</strong> — {_esc(o.subject.name)}</td>
  <td>{kind_badge}</td>
  <td>
    <div class="actions">
      <button type="button" class="sm ghost"
        onclick="toggleOfferingElective('{o.id}', {next_elec})">{toggle_lbl}</button>
      <button type="button" class="sm danger"
        onclick="removeOffering('{o.id}', '{_esc(o.subject.code)}', {o.semester})">Remove</button>
    </div>
  </td>
</tr>"""
        if not offering_rows:
            offering_rows = "<tr><td colspan='6'>No semester offerings assigned yet.</td></tr>"

        doc_rows = ""
        doc_version_options: list[dict[str, str]] = []
        for doc in docs:
            unit_label = f"Unit {doc.unit.unit_order}: {doc.unit.title}" if doc.unit else "—"
            pub = _is_pub(doc)
            ver = _ver_num(doc)
            pub_badge = (
                "<span class='badge pub'>Published</span>"
                if pub
                else "<span class='badge draft'>Draft</span>"
            )
            next_pub = "false" if pub else "true"
            pub_btn_lbl = "Unpublish" if pub else "Publish"
            s_offs = offerings_by_subj.get(doc.subject_id, [])
            sems_csv = ",".join(str(o.semester) for o in s_offs)
            progs_csv = "|".join(o.program for o in s_offs)
            search_blob = (
                f"{doc.subject.university} {doc.subject.code} {doc.subject.name} "
                f"{doc.title} {doc.source_filename} {unit_label}"
            ).lower()
            doc_version_options.append(
                {
                    "id": str(doc.id),
                    "subject_code": doc.subject.code,
                    "university": doc.subject.university,
                    "label": f"[{doc.subject.code}] {doc.title} (v{ver} - "
                    f"{'Published' if pub else 'Draft'})",
                }
            )
            doc_rows += f"""
<tr class="filter-row" data-uni="{_esc(doc.subject.university)}"
    data-progs="{_esc(progs_csv)}" data-sems="{_esc(sems_csv)}"
    data-status="{'published' if pub else 'draft'}" data-search="{_esc(search_blob)}">
  <td><strong>[{_esc(doc.subject.university)}] {_esc(doc.subject.code)}</strong></td>
  <td>
    <a href="/ui/documents/{doc.id}"><strong>{_esc(doc.title)}</strong></a>
    <span class="badge ver">v{ver}</span>
  </td>
  <td>{_esc(unit_label)}</td>
  <td>{_esc(doc.doc_type)}</td>
  <td>{doc.total_pages}</td>
  <td><span class="badge">{_esc(doc.ingestion_status)}</span>{pub_badge}</td>
  <td>
    <div class="actions">
      <button type="button" class="sm {'ghost' if pub else ''}"
        onclick="toggleDocPublish('{doc.id}', {next_pub})">{pub_btn_lbl}</button>
      <button type="button" class="sm ghost"
        onclick="startNewVersion(
          '{doc.id}', '{_esc(doc.subject.code)}', '{_esc(doc.subject.university)}'
        )">+ Version</button>
      <a class="btn sm ghost" href="/ui/documents/{doc.id}">Inspect</a>
      <button type="button" class="sm danger"
        onclick="deleteDoc('{doc.id}', '{_esc(doc.title)}')">Delete</button>
    </div>
  </td>
</tr>"""
        if not doc_rows:
            doc_rows = "<tr><td colspan='7'>No documents ingested yet.</td></tr>"

    docs_json = json.dumps(doc_version_options)
    units_json = json.dumps(
        {
            f"{s.university}::{s.code}": [
                {"unit_order": u.unit_order, "title": u.title}
                for u in units_by_subj.get(s.id, [])
            ]
            for s in subjects
        }
    )

    body = f"""
<div class="kpi-grid">
  <div class="kpi"><div class="val">{len(subjects)}</div><div class="lbl">Subjects</div></div>
  <div class="kpi"><div class="val">{len(offerings)}</div>
    <div class="lbl">Semester Offerings</div></div>
  <div class="kpi"><div class="val">{published_count}</div>
    <div class="lbl">Published Docs</div></div>
  <div class="kpi"><div class="val">{draft_count}</div>
    <div class="lbl">Draft / Staged Versions</div></div>
</div>

<div class="card">
  <div class="filter-bar">
    <div>
      <label for="filter-q">Search Courses, Offerings, or Materials</label>
      <input id="filter-q" type="search" placeholder="Filter by code, name, program, title..." />
    </div>
    <div>
      <label for="filter-uni">University</label>
      <select id="filter-uni"><option value="">All Universities</option>{uni_options}</select>
    </div>
    <div>
      <label for="filter-prog">Program</label>
      <select id="filter-prog"><option value="">All Programs</option>{prog_options}</select>
    </div>
    <div>
      <label for="filter-sem">Semester</label>
      <select id="filter-sem"><option value="">All Semesters</option>{sem_options}</select>
    </div>
    <div>
      <label for="filter-status">Doc Status</label>
      <select id="filter-status">
        <option value="">All Statuses</option>
        <option value="published">Published</option>
        <option value="draft">Draft</option>
      </select>
    </div>
    <div>
      <button type="button" class="ghost" id="clear-filters" style="margin-top:0;">Reset</button>
    </div>
  </div>
</div>

<div class="tabs">
  <button type="button" class="tab-btn active"
    data-tab="courses">Courses &amp; Units ({len(subjects)})</button>
  <button type="button" class="tab-btn"
    data-tab="curriculum">Curriculum &amp; Electives ({len(offerings)})</button>
  <button type="button" class="tab-btn"
    data-tab="materials">Materials &amp; Versions ({len(docs)})</button>
</div>

<section id="tab-courses" class="tab-panel active">
  <div class="grid-2">
    <div class="card">
      <details id="subject-details">
        <summary>+ Add New Subject</summary>
        <form id="subject-form" style="margin-top:10px;">
          <label>University</label>
          <input name="university" value="Default" required />
          <label>Subject Code</label>
          <input name="code" placeholder="CSET245" required />
          <label>Course Name</label>
          <input name="name" placeholder="Image Segmentation" required />
          <label>Term (optional)</label>
          <input name="term" placeholder="Fall 2026" />
          <button type="submit">Add Subject</button>
          <span id="subject-status" class="status-msg"></span>
        </form>
      </details>
    </div>
    <div class="card">
      <details id="unit-details">
        <summary>+ Add Course Unit</summary>
        <form id="unit-form" style="margin-top:10px;">
          <label>Subject</label>
          <select name="subject_code" id="unit-subject-select" required>{subj_options}</select>
          <label>Unit Number</label>
          <input type="number" name="unit_order" value="1" min="1" required />
          <label>Unit Title</label>
          <input name="title" placeholder="Introduction &amp; Foundations" required />
          <button type="submit">Create Unit</button>
          <span id="unit-status" class="status-msg"></span>
        </form>
      </details>
    </div>
  </div>

  <div class="card">
    <h2>Registered Subjects</h2>
    <table class="doc-list">
      <thead>
        <tr>
          <th>University</th><th>Code</th><th>Course Name</th><th>Term</th>
          <th>Assigned Semesters</th><th>Units</th><th>Docs</th><th>Actions</th>
        </tr>
      </thead>
      <tbody>{subject_rows}</tbody>
    </table>
  </div>
</section>

<section id="tab-curriculum" class="tab-panel">
  <div class="card">
    <h2>Assign Subject to Semester</h2>
    <form id="curriculum-form" class="grid-2">
      <div>
        <label>University (auto-synced from Subject)</label>
        <input name="university" value="Default" required />
        <label>Program / Degree</label>
        <input name="program" placeholder="BTech CSE" required />
        <label>Semester (1-8)</label>
        <input type="number" name="semester" min="1" max="8" value="5" required />
      </div>
      <div>
        <label>Subject</label>
        <select name="subject_code" id="curriculum-subject-select" required>{subj_options}</select>
        <label>Elective Group (optional)</label>
        <input name="elective_group" placeholder="AI Track" />
        <label style="display:flex;align-items:center;margin-top:10px;">
          <input type="checkbox" name="is_elective" value="true" />
          Mark as Elective Course
        </label>
        <button type="submit">Assign to Semester</button>
        <span id="curriculum-status" class="status-msg"></span>
      </div>
    </form>
  </div>

  <div class="card">
    <h2>Semester Curriculum &amp; Electives</h2>
    <table class="doc-list">
      <thead>
        <tr><th>University</th><th>Program</th><th>Semester</th><th>Subject</th><th>Type</th><th>Actions</th></tr>
      </thead>
      <tbody>{offering_rows}</tbody>
    </table>
  </div>
</section>

<section id="tab-materials" class="tab-panel">
  <div class="card">
    <h2>Upload Course Material or New Version (.pdf, .pptx, .docx)</h2>
    <form id="upload-form" class="grid-2">
      <div>
        <label>Subject</label>
        <select name="subject_code" id="upload-subject-select" required>{subj_options}</select>
        <label>Unit (optional)</label>
        <select name="unit_order" id="upload-unit-select">
          <option value="">(No Unit)</option>
        </select>
        <label>Upload as New Version of Existing Doc (optional)</label>
        <select name="parent_document_id" id="upload-parent-select">
          <option value="">New standalone document (v1)</option>
        </select>
        <div id="version-hint" class="hint-box" style="display:none;">
          New versions are processed as <strong>Draft</strong> so students continue receiving the
          current published version until you inspect the slides and publish.
        </div>
      </div>
      <div>
        <label>File</label>
        <input type="file" name="file" accept=".pdf,.pptx,.docx" required />
        <label>Document Type</label>
        <select name="doc_type">
          <option value="slides">slides</option>
          <option value="textbook">textbook</option>
          <option value="notes">notes</option>
          <option value="lab">lab</option>
          <option value="paper">paper</option>
        </select>
        <label>Document Order</label>
        <input type="number" name="doc_order" value="1" min="0" />
        <label style="display:flex;align-items:center;margin-top:10px;">
          <input type="checkbox" id="upload-publish-chk" name="is_published" value="true" checked />
          Publish immediately to enrolled students
        </label>
        <button type="submit">Upload &amp; Ingest</button>
        <span id="upload-status" class="status-msg"></span>
      </div>
    </form>
  </div>

  <div class="card">
    <h2>Ingested Documents &amp; Version Status</h2>
    <table class="doc-list">
      <thead>
        <tr>
          <th>Course</th><th>Title &amp; Version</th><th>Unit</th>
          <th>Type</th><th>Pages</th><th>Status</th><th>Actions</th>
        </tr>
      </thead>
      <tbody>{doc_rows}</tbody>
    </table>
  </div>
</section>

<script>
const UNITS_BY_SUBJ = {units_json};
const DOC_VERSIONS = {docs_json};

function switchTab(tabName) {{
  document.querySelectorAll('.tab-btn').forEach(
    b => b.classList.toggle('active', b.dataset.tab === tabName)
  );
  document.querySelectorAll('.tab-panel').forEach(
    p => p.classList.toggle('active', p.id === 'tab-' + tabName)
  );
  sessionStorage.setItem('acadmess_active_tab', tabName);
}}
document.querySelectorAll('.tab-btn').forEach(btn => {{
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
}});
const savedTab = sessionStorage.getItem('acadmess_active_tab');
if (savedTab && document.getElementById('tab-' + savedTab)) {{ switchTab(savedTab); }}

function applyFilters() {{
  const q = document.getElementById('filter-q').value.trim().toLowerCase();
  const uni = document.getElementById('filter-uni').value;
  const prog = document.getElementById('filter-prog').value;
  const sem = document.getElementById('filter-sem').value;
  const st = document.getElementById('filter-status').value;

  document.querySelectorAll('tr.filter-row').forEach(tr => {{
    const matchQ = !q || (tr.dataset.search || '').includes(q);
    const matchUni = !uni || tr.dataset.uni === uni;
    const progs = (tr.dataset.progs || '').split('|').filter(Boolean);
    const sems = (tr.dataset.sems || '').split(',').filter(Boolean);
    const matchProg = !prog || progs.includes(prog);
    const matchSem = !sem || sems.includes(sem);
    const rowSt = tr.dataset.status || '';
    const matchSt = !st || !rowSt || rowSt === st;
    tr.style.display = (matchQ && matchUni && matchProg && matchSem && matchSt) ? '' : 'none';
  }});
}}
['filter-q', 'filter-uni', 'filter-prog', 'filter-sem', 'filter-status'].forEach(id => {{
  document.getElementById(id).addEventListener('input', applyFilters);
  document.getElementById(id).addEventListener('change', applyFilters);
}});
document.getElementById('clear-filters').addEventListener('click', () => {{
  ['filter-q', 'filter-uni', 'filter-prog', 'filter-sem', 'filter-status'].forEach(id => {{
    document.getElementById(id).value = '';
  }});
  applyFilters();
}});

function selectSubjectOption(selId, code, uni) {{
  const sel = document.getElementById(selId);
  for (const opt of sel.options) {{
    if (opt.value === code && (!uni || opt.dataset.uni === uni)) {{
      opt.selected = true;
      break;
    }}
  }}
  sel.dispatchEvent(new Event('change'));
}}

function quickPickSubject(tab, code, uni) {{
  switchTab(tab);
  if (tab === 'materials') {{
    selectSubjectOption('upload-subject-select', code, uni);
  }} else if (tab === 'curriculum') {{
    selectSubjectOption('curriculum-subject-select', code, uni);
    document.querySelector('#curriculum-form input[name="university"]').value = uni;
  }}
}}

function quickAddUnit(code, uni) {{
  switchTab('courses');
  document.getElementById('unit-details').open = true;
  selectSubjectOption('unit-subject-select', code, uni);
}}

function syncUploadPickers() {{
  const sel = document.getElementById('upload-subject-select');
  const opt = sel.selectedOptions[0];
  if (!opt) return;
  const key = opt.dataset.uni + '::' + opt.value;
  const unitSel = document.getElementById('upload-unit-select');
  unitSel.innerHTML = '<option value="">(No Unit)</option>';
  (UNITS_BY_SUBJ[key] || []).forEach(u => {{
    const o = document.createElement('option');
    o.value = String(u.unit_order);
    o.textContent = 'Unit ' + u.unit_order + ': ' + u.title;
    unitSel.appendChild(o);
  }});
  const parentSel = document.getElementById('upload-parent-select');
  parentSel.innerHTML = '<option value="">New standalone document (v1)</option>';
  DOC_VERSIONS.filter(
    d => d.subject_code === opt.value && d.university === opt.dataset.uni
  ).forEach(d => {{
    const o = document.createElement('option');
    o.value = d.id;
    o.textContent = d.label;
    parentSel.appendChild(o);
  }});
  syncVersionCheckbox();
}}
function syncVersionCheckbox() {{
  const hasParent = Boolean(document.getElementById('upload-parent-select').value);
  const chk = document.getElementById('upload-publish-chk');
  const hint = document.getElementById('version-hint');
  if (hasParent) {{
    chk.checked = false;
    chk.disabled = true;
    hint.style.display = 'block';
  }} else {{
    chk.disabled = false;
    hint.style.display = 'none';
  }}
}}
document.getElementById('upload-subject-select').addEventListener('change', syncUploadPickers);
document.getElementById('upload-parent-select').addEventListener('change', syncVersionCheckbox);
syncUploadPickers();

document.getElementById('curriculum-subject-select').addEventListener('change', (e) => {{
  const opt = e.target.selectedOptions[0];
  if (opt && opt.dataset.uni) {{
    document.querySelector('#curriculum-form input[name="university"]').value = opt.dataset.uni;
  }}
}});

function startNewVersion(docId, code, uni) {{
  switchTab('materials');
  selectSubjectOption('upload-subject-select', code, uni);
  document.getElementById('upload-parent-select').value = docId;
  syncVersionCheckbox();
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}}

document.getElementById('subject-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const fd = new FormData(e.target);
  const res = await fetch('/api/subjects', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      university: fd.get('university'),
      code: fd.get('code'),
      name: fd.get('name'),
      term: fd.get('term') || null
    }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ document.getElementById('subject-status').textContent = await res.text(); }}
}});

document.getElementById('unit-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const fd = new FormData(e.target);
  const sel = document.getElementById('unit-subject-select');
  const uni = sel.selectedOptions[0] ? sel.selectedOptions[0].dataset.uni : 'Default';
  const code = encodeURIComponent(fd.get('subject_code'));
  const res = await fetch(
    '/api/subjects/' + code + '/units?university=' + encodeURIComponent(uni), {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      unit_order: Number(fd.get('unit_order')),
      title: fd.get('title')
    }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ document.getElementById('unit-status').textContent = await res.text(); }}
}});

document.getElementById('curriculum-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const fd = new FormData(e.target);
  const sel = document.getElementById('curriculum-subject-select');
  const uni = (sel && sel.selectedOptions.length && sel.selectedOptions[0].dataset.uni)
    ? sel.selectedOptions[0].dataset.uni
    : fd.get('university');
  const res = await fetch('/api/curriculum', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      university: uni,
      program: fd.get('program'),
      semester: Number(fd.get('semester')),
      subject_code: fd.get('subject_code'),
      is_elective: fd.get('is_elective') === 'true',
      elective_group: fd.get('elective_group') || null
    }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ document.getElementById('curriculum-status').textContent = await res.text(); }}
}});

async function toggleOfferingElective(id, nextElective) {{
  const res = await fetch('/api/curriculum/' + id, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_elective: nextElective }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

async function removeOffering(id, code, sem) {{
  const msg = 'Remove ' + code + ' from Sem ' + sem + '? (Slides stay intact.)';
  if (!confirm(msg)) return;
  const res = await fetch('/api/curriculum/' + id, {{ method: 'DELETE' }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

async function pollIngestionJob(jobId, statusEl, onDone) {{
  for (let i = 0; i < 300; i++) {{
    const r = await fetch('/api/jobs/' + jobId);
    if (!r.ok) {{
      statusEl.textContent = 'Job check failed: ' + (await r.text());
      return;
    }}
    const j = await r.json();
    statusEl.textContent = 'Status: ' + j.status + ' (' + j.stage + ')...';
    if (j.status === 'completed') {{
      onDone(j);
      return;
    }}
    if (j.status === 'failed') {{
      statusEl.textContent = 'Failed: ' + (j.error_message || 'Unknown error');
      return;
    }}
    await new Promise(res => setTimeout(res, 1000));
  }}
  statusEl.textContent = 'Still processing in background; refresh shortly.';
}}

document.getElementById('upload-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const statusEl = document.getElementById('upload-status');
  statusEl.textContent = 'Uploading & queuing...';
  const fd = new FormData(e.target);
  fd.set('async_mode', 'true');
  const parentId = fd.get('parent_document_id');
  if (!parentId) {{
    fd.delete('parent_document_id');
    if (!fd.has('is_published')) {{ fd.set('is_published', 'false'); }}
  }} else {{
    fd.set('is_published', 'false');
  }}
  if (!fd.get('unit_order')) {{ fd.delete('unit_order'); }}
  const sel = document.getElementById('upload-subject-select');
  if (sel.selectedOptions.length && sel.selectedOptions[0].dataset.uni) {{
    fd.set('university', sel.selectedOptions[0].dataset.uni);
  }}
  const res = await fetch('/api/documents/upload', {{ method: 'POST', body: fd }});
  if (res.status === 202) {{
    const job = await res.json();
    await pollIngestionJob(job.job_id, statusEl, (done) => {{
      window.location.href = '/ui/documents/' + done.document_id;
    }});
  }} else if (res.ok) {{
    const data = await res.json();
    window.location.href = '/ui/documents/' + data.document_id;
  }} else {{
    statusEl.textContent = await res.text();
  }}
}});

async function toggleDocPublish(docId, nextPub) {{
  const res = await fetch('/api/documents/' + docId, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: nextPub }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

async function deleteDoc(docId, title) {{
  if (!confirm('Delete document "' + title + '" and its rendered slides?')) return;
  const res = await fetch('/api/documents/' + docId, {{ method: 'DELETE' }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}
</script>
"""
    return _layout("Library", body, show_logout=container.settings.org_mode)


@router.get("/ui/documents/{document_id}", response_class=HTMLResponse)
def slide_inspector(
    document_id: uuid.UUID,
    container: AdminUiDep,
) -> HTMLResponse:
    with container.session_provider() as session:
        doc = session.scalar(
            select(Document)
            .options(
                selectinload(Document.subject),
                selectinload(Document.pages).selectinload(Page.tables),
                selectinload(Document.pages).selectinload(Page.visual_assets),
            )
            .where(Document.id == document_id)
        )
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
            )

        group_id = getattr(doc, "version_group_id", None)
        if group_id is not None:
            versions = list(
                session.scalars(
                    select(Document)
                    .where(Document.version_group_id == group_id)
                    .order_by(Document.version_number.desc(), Document.created_at.desc())
                ).all()
            )
        else:
            versions = [doc]

        is_pub = _is_pub(doc)
        ver = _ver_num(doc)
        pub_btn_label = (
            "Unpublish (Make Draft)"
            if is_pub
            else f"Publish v{ver} (Replace Live)"
        )
        next_pub = "false" if is_pub else "true"

        version_rows = ""
        for v in versions:
            v_pub = _is_pub(v)
            v_num = _ver_num(v)
            v_badge = (
                "<span class='badge pub'>LIVE</span>"
                if v_pub
                else "<span class='badge draft'>Draft / Archived</span>"
            )
            current_tag = " <strong>(Viewing)</strong>" if v.id == doc.id else ""
            created = v.created_at.strftime("%Y-%m-%d %H:%M") if v.created_at else "—"
            action_btn = (
                "<span class='badge'>Active</span>"
                if v_pub
                else (
                    f"<button type='button' class='sm' "
                    f"onclick=\"publishVersion('{v.id}')\">"
                    f"{'Rollback / ' if v_num < ver else ''}Publish v{v_num}</button>"
                )
            )
            version_rows += (
                f"<tr>"
                f"<td><span class='badge ver'>v{v_num}</span>{current_tag}</td>"
                f"<td>{_esc(v.source_filename)}</td>"
                f"<td>{v.total_pages}</td>"
                f"<td>{v_badge}</td>"
                f"<td>{_esc(created)}</td>"
                f"<td><div class='actions'>"
                f"<a class='btn sm ghost' href='/ui/documents/{v.id}'>Inspect</a>"
                f"{action_btn}"
                f"</div></td>"
                f"</tr>"
            )

        sorted_pages = sorted(doc.pages, key=lambda p: p.page_number)
        jump_links = "".join(
            f"<a href='#page-{p.page_number}'>Slide {p.page_number}</a>"
            for p in sorted_pages
        )

        page_cards: list[str] = []
        for page in sorted_pages:
            badges = [f"<span class='badge'>Page {page.page_number}</span>"]
            if page.has_visuals:
                badges.append("<span class='badge'>visuals</span>")
            if page.has_tables:
                badges.append("<span class='badge'>tables</span>")
            if page.has_equations:
                badges.append("<span class='badge'>equations</span>")

            if page.rendered_image_key:
                left_html = (
                    f"<img class='slide-img' src='/api/pages/{page.id}/image' "
                    f"alt='Page {page.page_number}' />"
                )
            else:
                left_html = "<p class='badge'>No rendered slide image stored.</p>"

            tables_html = "".join(
                f"<h4>Table {t.table_index + 1}</h4><pre>{_esc(t.markdown_table)}</pre>"
                for t in sorted(page.tables, key=lambda item: item.table_index)
            )
            notes_html = (
                f"<h4>Speaker Notes</h4><pre>{_esc(page.speaker_notes)}</pre>"
                if page.speaker_notes
                else ""
            )

            assets_html = ""
            for asset in sorted(page.visual_assets, key=lambda a: a.asset_index):
                assets_html += f"""
<div class="card" style="margin-top:12px;">
  <div><strong>Visual Asset #{asset.asset_index + 1}</strong>
    ({_esc(asset.asset_type)} / {_esc(asset.confidence)})</div>
  <img class="crop-img" src="/api/assets/{asset.id}/image" alt="Asset {asset.asset_index}" />
  <form class="asset-form" data-asset-id="{asset.id}">
    <label>Title</label>
    <input name="title" value="{_esc(asset.title or '')}" />
    <label>Description</label>
    <textarea name="description" rows="3">{_esc(asset.description)}</textarea>
    <label>Extracted LaTeX</label>
    <input name="extracted_latex" value="{_esc(asset.extracted_latex or '')}" />
    <button type="submit">Save Asset Metadata</button>
    <span class="status-msg"></span>
  </form>
</div>"""

            page_cards.append(
                f"""
<div class="card" id="page-{page.page_number}">
  <div style="margin-bottom:10px;">
    {''.join(badges)}
    <strong>{_esc(page.slide_title or f'Page {page.page_number}')}</strong>
  </div>
  <div class="slide-split">
    <div>{left_html}</div>
    <div>
      <h4>Extracted Markdown</h4>
      <pre>{_esc(page.clean_markdown or page.raw_text)}</pre>
      {notes_html}
      {tables_html}
      {assets_html}
    </div>
  </div>
</div>"""
            )

        body = f"""
<div class="card">
  <div style="display:flex; justify-content:space-between; align-items:center;
    flex-wrap:wrap; gap:12px;">
    <div>
      <h1 style="margin-bottom:4px;">{_esc(doc.title)} <span class="badge ver">v{ver}</span></h1>
      <div>
        <span class="badge">[{_esc(doc.subject.university)}] {_esc(doc.subject.code)}</span>
        <span class="badge">{_esc(doc.doc_type)}</span>
        <span class="badge">{doc.total_pages} pages</span>
        <span class="badge">{_esc(doc.ingestion_status)}</span>
        <span class="badge {'pub' if is_pub else 'draft'}">
          {'Published' if is_pub else 'Draft'}</span>
      </div>
    </div>
    <div class="actions">
      <button id="publish-btn">{pub_btn_label}</button>
      <button class="secondary" id="reprocess-btn">Reprocess Document</button>
      <button class="danger" id="delete-doc-btn">Delete</button>
      <a class="btn ghost" href="/">&larr; Back to Dashboard</a>
    </div>
  </div>
  <div class="jump-strip">{jump_links}</div>
</div>

<div class="grid-2">
  <div class="card">
    <h3>Version History &amp; Rollback</h3>
    <table class="doc-list">
      <thead><tr><th>Ver</th><th>File</th><th>Pages</th><th>Status</th><th>Uploaded</th><th>Actions</th></tr></thead>
      <tbody>{version_rows}</tbody>
    </table>
  </div>
  <div class="card">
    <h3>Upload Updated Version (Staged as Draft)</h3>
    <p style="font-size:0.86rem;color:var(--muted);margin-top:0;">
      Extracts and renders the updated file into a Draft version so you can verify slides
      before replacing the live student copy.
    </p>
    <form id="new-version-form">
      <label>Updated File (.pdf, .pptx, .docx)</label>
      <input type="file" name="file" accept=".pdf,.pptx,.docx" required />
      <label>Title (optional override)</label>
      <input name="title" value="{_esc(doc.title)}" />
      <button type="submit">Upload Draft Version</button>
      <span id="new-version-status" class="status-msg"></span>
    </form>
  </div>
</div>

{''.join(page_cards)}
<script>
document.querySelectorAll('.asset-form').forEach((form) => {{
  form.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const id = form.dataset.assetId;
    const msg = form.querySelector('.status-msg');
    msg.textContent = 'Saving...';
    const fd = new FormData(form);
    const res = await fetch('/api/assets/' + id, {{
      method: 'PATCH',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        title: fd.get('title') || null,
        description: fd.get('description'),
        extracted_latex: fd.get('extracted_latex') || null,
        confidence: 'high',
        reembed: true
      }})
    }});
    msg.textContent = res.ok ? 'Saved!' : 'Error: ' + (await res.text());
  }});
}});

async function publishVersion(id) {{
  const res = await fetch('/api/documents/' + id, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: true }})
  }});
  if (res.ok) {{ window.location.href = '/ui/documents/' + id; }}
  else {{ alert(await res.text()); }}
}}

document.getElementById('publish-btn').addEventListener('click', async () => {{
  const res = await fetch('/api/documents/{doc.id}', {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: {next_pub} }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}});

async function pollJob(jobId, statusEl, onDone) {{
  for (let i = 0; i < 300; i++) {{
    const r = await fetch('/api/jobs/' + jobId);
    if (!r.ok) {{ statusEl.textContent = await r.text(); return; }}
    const j = await r.json();
    statusEl.textContent = 'Status: ' + j.status + ' (' + j.stage + ')...';
    if (j.status === 'completed') {{ onDone(j); return; }}
    if (j.status === 'failed') {{
      statusEl.textContent = 'Failed: ' + (j.error_message || 'Unknown error');
      return;
    }}
    await new Promise(res => setTimeout(res, 1000));
  }}
}}

document.getElementById('reprocess-btn').addEventListener('click', async () => {{
  const btn = document.getElementById('reprocess-btn');
  btn.textContent = 'Queuing...';
  const url = '/api/documents/{doc.id}/reprocess?async_mode=true';
  const res = await fetch(url, {{ method: 'POST' }});
  if (res.status === 202) {{
    const job = await res.json();
    await pollJob(job.job_id, btn, () => location.reload());
  }} else if (res.ok) {{ location.reload(); }}
  else {{ btn.textContent = 'Failed'; alert(await res.text()); }}
}});

document.getElementById('delete-doc-btn').addEventListener('click', async () => {{
  if (!confirm('Delete this document version permanently?')) return;
  const res = await fetch('/api/documents/{doc.id}', {{ method: 'DELETE' }});
  if (res.ok) {{ window.location.href = '/'; }}
  else {{ alert(await res.text()); }}
}});

document.getElementById('new-version-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const msg = document.getElementById('new-version-status');
  msg.textContent = 'Uploading Draft version...';
  const fd = new FormData(e.target);
  fd.set('async_mode', 'true');
  const res = await fetch('/api/documents/{doc.id}/versions', {{ method: 'POST', body: fd }});
  if (res.status === 202) {{
    const job = await res.json();
    await pollJob(job.job_id, msg, (done) => {{
      window.location.href = '/ui/documents/' + done.document_id;
    }});
  }} else if (res.ok) {{
    const data = await res.json();
    window.location.href = '/ui/documents/' + data.document_id;
  }} else {{
    msg.textContent = await res.text();
  }}
}});
</script>
"""
    return _layout(doc.title, body, show_logout=container.settings.org_mode)
