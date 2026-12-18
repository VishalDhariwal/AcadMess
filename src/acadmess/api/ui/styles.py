"""Shared light-mode SaaS design system CSS tokens and layout rules."""

# CSS declarations are embedded as a single stylesheet string.
# ruff: noqa: E501

UI_CSS = """
:root {
  --bg: #f9fafb;
  --surface: #ffffff;
  --surface-subtle: #f3f4f6;
  --border: #e5e7eb;
  --border-strong: #d1d5db;
  --text: #111827;
  --text-secondary: #4b5563;
  --muted: #6b7280;
  --accent: #2563eb;
  --accent-hover: #1d4ed8;
  --accent-soft: #eff6ff;
  --accent-text: #1e40af;
  --purple-soft: #f3e8ff;
  --purple-text: #7e22ce;
  --emerald-soft: #ecfdf5;
  --emerald-text: #047857;
  --amber-soft: #fffbeb;
  --amber-text: #b45309;
  --danger: #dc2626;
  --danger-soft: #fef2f2;
  --radius-sm: 8px;
  --radius-md: 10px;
  --radius-lg: 12px;
  --shadow-xs: 0 1px 2px rgba(17, 24, 39, 0.04);
  --shadow-lg: 0 20px 45px rgba(17, 24, 39, 0.14);
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}
a { color: inherit; text-decoration: none; }

/* App Shell */
.app-shell { display: flex; min-height: 100vh; }
.sidebar {
  width: 248px;
  flex-shrink: 0;
  background: var(--surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 16px 12px;
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
}
.brand-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 8px 14px;
  font-weight: 700;
  font-size: 1.12rem;
  letter-spacing: -0.01em;
}
.brand-mark {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: #ffffff;
  border: 1px solid var(--border);
  padding: 3px;
  display: grid;
  place-items: center;
}
.ws-picker-wrap { margin-bottom: 14px; }
.ws-picker-form { margin: 0; }
.ws-picker {
  width: 100%;
  padding: 9px 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--surface);
  color: var(--text);
  font-size: 0.84rem;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-xs);
}
.ws-picker:focus { outline: 2px solid #bfdbfe; border-color: var(--accent); }

.nav-section-lbl {
  font-size: 0.71rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
  padding: 12px 10px 4px;
}
.nav-list { display: flex; flex-direction: column; gap: 3px; }
.nav-link {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: var(--radius-sm);
  font-size: 0.89rem;
  font-weight: 500;
  color: var(--text-secondary);
  transition: background 0.12s ease, color 0.12s ease;
}
.nav-link:hover { background: var(--surface-subtle); color: var(--text); }
.nav-link.active {
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}

.storage-box {
  margin-top: 16px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--surface);
}
.storage-title { font-size: 0.8rem; font-weight: 700; margin-bottom: 4px; }
.storage-meta { font-size: 0.76rem; color: var(--muted); margin-bottom: 8px; }
.progress-track {
  width: 100%;
  height: 6px;
  background: #e5e7eb;
  border-radius: 999px;
  overflow: hidden;
  margin-bottom: 8px;
}
.progress-fill { height: 100%; background: var(--accent); border-radius: 999px; }
.storage-manage {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--accent);
}
.storage-manage:hover { text-decoration: underline; }

/* Main Column & Topbar */
.main-col { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.topbar {
  height: 62px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 0 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  position: sticky;
  top: 0;
  z-index: 20;
}
.topbar-left { display: flex; align-items: center; gap: 12px; flex: 1; max-width: 440px; }
.mobile-menu-btn {
  display: none;
  border: 1px solid var(--border);
  background: var(--surface);
  border-radius: var(--radius-sm);
  padding: 6px 8px;
  cursor: pointer;
  color: var(--text);
}
.search-shell {
  position: relative;
  flex: 1;
  display: flex;
  align-items: center;
}
.search-shell .search-ico {
  position: absolute;
  left: 11px;
  color: var(--muted);
  display: flex;
  pointer-events: none;
}
.search-shell input {
  width: 100%;
  padding: 8px 46px 8px 34px;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--bg);
  font: inherit;
  font-size: 0.87rem;
  color: var(--text);
}
.search-shell input:focus {
  outline: 2px solid #bfdbfe;
  border-color: var(--accent);
  background: var(--surface);
}
.kbd-hint {
  position: absolute;
  right: 9px;
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--muted);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 5px;
  padding: 1px 6px;
  pointer-events: none;
}
.topbar-right { display: flex; align-items: center; gap: 10px; position: relative; }
.icon-btn {
  position: relative;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.icon-btn:hover { background: var(--surface-subtle); color: var(--text); }
.notif-dot {
  position: absolute;
  top: 7px;
  right: 8px;
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--accent);
  display: none;
}
.notif-dot.on { display: block; }
.user-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  background: transparent;
  cursor: pointer;
  font: inherit;
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--text);
}
.user-trigger:hover { background: var(--surface-subtle); }
.account-menu { position: relative; }
.account-menu > summary { list-style: none; }
.account-menu > summary::-webkit-details-marker { display: none; }
.account-menu[open] > .popover { display: block; }
.avatar {
  width: 30px;
  height: 30px;
  border-radius: 999px;
  background: var(--accent);
  color: #fff;
  font-size: 0.8rem;
  font-weight: 700;
  display: grid;
  place-items: center;
}
.popover {
  position: absolute;
  top: 46px;
  right: 0;
  width: 280px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  padding: 8px;
  display: none;
  z-index: 40;
}
.popover.open { display: block; }
.popover-hdr {
  padding: 6px 10px 8px;
  border-bottom: 1px solid var(--border);
  margin-bottom: 4px;
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--muted);
}
.popover-item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  border: 0;
  background: transparent;
  font: inherit;
  font-size: 0.85rem;
  color: var(--text);
  cursor: pointer;
}
.popover-item:hover { background: var(--surface-subtle); }
.popover-item.danger { color: var(--danger); }

.content-wrap {
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding: 26px 28px 56px;
}

/* Hero, Buttons & Cards */
.hero-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.hero-title { margin: 0 0 3px; font-size: 1.55rem; font-weight: 700; letter-spacing: -0.02em; }
.hero-sub { margin: 0; color: var(--muted); font-size: 0.92rem; }
.cta-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 9px 15px;
  border-radius: var(--radius-sm);
  font: inherit;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: background 0.12s ease, border-color 0.12s ease;
}
.btn-primary { background: var(--accent); color: #fff; }
.btn-primary:hover { background: var(--accent-hover); }
.btn-outline {
  background: var(--surface);
  color: var(--text);
  border-color: var(--border);
  box-shadow: var(--shadow-xs);
}
.btn-outline:hover { background: var(--surface-subtle); border-color: var(--border-strong); }
.btn-danger { background: var(--danger); color: #fff; }
.btn-sm { padding: 5px 10px; font-size: 0.79rem; }

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
}
.card-pad { padding: 20px; margin-bottom: 18px; }

/* Unified 4-segment KPI Strip */
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
  margin-bottom: 24px;
  overflow: hidden;
}
.kpi-cell {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 20px;
  border-right: 1px solid var(--border);
}
.kpi-cell:last-child { border-right: 0; }
.stat-ico {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-md);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.ico-blue { background: var(--accent-soft); color: var(--accent); }
.ico-slate { background: #f1f5f9; color: #475569; }
.ico-purple { background: var(--purple-soft); color: var(--purple-text); }
.ico-emerald { background: var(--emerald-soft); color: var(--emerald-text); }
.ico-amber { background: var(--amber-soft); color: var(--amber-text); }
.kpi-val { font-size: 1.08rem; font-weight: 700; line-height: 1.25; }
.kpi-sub { font-size: 0.8rem; color: var(--muted); }

/* Section Header & Subject Grid */
.section-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.section-title { margin: 0; font-size: 1.08rem; font-weight: 700; letter-spacing: -0.01em; }
.text-action {
  background: transparent;
  border: 0;
  color: var(--accent);
  font: inherit;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.text-action:hover { text-decoration: underline; }

.subject-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 16px;
  margin-bottom: 26px;
}
.subject-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 18px;
  box-shadow: var(--shadow-xs);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 14px;
  transition: border-color 0.12s ease, box-shadow 0.12s ease;
}
.subject-card:hover {
  border-color: var(--border-strong);
  box-shadow: 0 4px 12px rgba(17, 24, 39, 0.05);
}
.subj-top { display: flex; align-items: flex-start; gap: 13px; }
.subj-title { margin: 0 0 2px; font-size: 0.98rem; font-weight: 700; }
.subj-meta { font-size: 0.81rem; color: var(--muted); }
.subj-preview {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78rem;
  color: var(--text-secondary);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 9px;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.subj-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid #f3f4f6;
}
.subj-publish-control {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 0.76rem;
  color: var(--muted);
}
.subj-publish-control .status-msg { margin: 0; }
.subj-publish-control .text-action:disabled { opacity: 0.6; cursor: wait; }
.text-action:focus-visible, .user-trigger:focus-visible, .nav-link:focus-visible {
  outline: 2px solid #93c5fd;
  outline-offset: 2px;
}

/* Materials Table Card */
.table-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.seg-pills {
  display: inline-flex;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 3px;
  gap: 2px;
}
.seg-pill {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 5px 11px;
  border-radius: 6px;
  cursor: pointer;
}
.seg-pill.active {
  background: var(--surface);
  color: var(--text);
  box-shadow: var(--shadow-xs);
}
.inline-search {
  width: 210px;
  padding: 6px 10px 6px 30px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font: inherit;
  font-size: 0.84rem;
  background: var(--surface);
}
table.data-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
table.data-table th {
  text-align: left;
  padding: 11px 16px;
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--muted);
  background: #fafafa;
  border-bottom: 1px solid var(--border);
}
table.data-table td {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  vertical-align: middle;
}
table.data-table tr:last-child td { border-bottom: 0; }
.badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  background: var(--surface-subtle);
  color: var(--text-secondary);
}
.badge.pub { background: var(--emerald-soft); color: var(--emerald-text); }
.badge.draft { background: var(--amber-soft); color: var(--amber-text); }
.badge.type { background: var(--accent-soft); color: var(--accent-text); }
.badge.ver { background: #f3f4f6; color: var(--text); font-family: ui-monospace, monospace; }
.file-badge {
  display: inline-grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 6px;
  font-size: 0.65rem;
  font-weight: 800;
  flex-shrink: 0;
}
.file-pdf { background: #fee2e2; color: #b91c1c; }
.file-pptx { background: #ffedd5; color: #c2410c; }
.file-docx { background: #dbeafe; color: #1d4ed8; }
.row-menu-wrap { position: relative; display: inline-block; }
.row-menu-pop {
  position: absolute;
  right: 0;
  top: 32px;
  width: 195px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  padding: 6px;
  display: none;
  z-index: 35;
}
.row-menu-pop.open { display: block; }

/* Forms & Modals */
.form-label {
  display: block;
  font-size: 0.81rem;
  font-weight: 600;
  color: var(--text-secondary);
  margin: 10px 0 4px;
}
.form-input, .form-select, .form-textarea {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font: inherit;
  font-size: 0.89rem;
  background: var(--surface);
  color: var(--text);
}
.form-input:focus, .form-select:focus, .form-textarea:focus {
  outline: 2px solid #bfdbfe;
  border-color: var(--accent);
}
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(17, 24, 39, 0.45);
  display: none;
  place-items: center;
  padding: 18px;
  z-index: 60;
}
.modal-backdrop.open { display: grid; }
.modal-card {
  width: 100%;
  max-width: 560px;
  max-height: 90vh;
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  padding: 22px;
}
.modal-hdr {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.modal-title { margin: 0; font-size: 1.1rem; font-weight: 700; }
.dropzone {
  border: 1.5px dashed var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg);
  padding: 18px;
  text-align: center;
  cursor: pointer;
  transition: border-color 0.12s ease, background 0.12s ease;
}
.dropzone.dragover { border-color: var(--accent); background: var(--accent-soft); }
.dropzone input[type="file"] { display: none; }
.hint-banner {
  background: var(--accent-soft);
  border: 1px solid #bfdbfe;
  color: var(--accent-text);
  padding: 10px 14px;
  border-radius: var(--radius-md);
  font-size: 0.85rem;
  margin-bottom: 16px;
}
.status-msg { font-size: 0.84rem; font-weight: 500; color: var(--emerald-text); margin-left: 8px; }
.status-msg.err { color: var(--danger); }

/* Slide Inspector */
.slide-split { display: grid; grid-template-columns: 1.05fr 1fr; gap: 20px; align-items: start; }
.slide-img { width: 100%; border: 1px solid var(--border); border-radius: var(--radius-sm); }
.crop-img { max-width: 100%; max-height: 220px; border: 1px solid var(--border);
  border-radius: 6px; }
pre.code-block {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 10px;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 0.85rem;
}

/* Study Groups */
.groups-page { max-width: 1120px; margin: 0 auto; }
.groups-page-header, .group-detail-header {
  display: flex; align-items: center; justify-content: space-between; gap: 24px;
  margin: 2px 0 24px;
}
.groups-eyebrow { margin-bottom: 5px; color: var(--accent-text); font-size: .73rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
.groups-page-header .hero-title, .group-detail-header .hero-title { font-size: clamp(1.65rem, 3vw, 2rem); }
.groups-page-header .hero-sub { max-width: 590px; line-height: 1.6; }
.groups-primary-actions, .group-detail-actions { flex: 0 0 auto; }
.groups-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 30px; }
.group-kpi { min-width: 0; padding: 17px 18px; }
.group-kpi-label, .group-kpi-foot { display: block; color: var(--muted); font-size: .78rem; }
.group-kpi strong { display: block; margin: 5px 0 2px; font-size: 1.55rem; line-height: 1.2; letter-spacing: -.035em; }
.group-kpi strong small { color: var(--muted); font-size: .92rem; font-weight: 550; letter-spacing: 0; }
.group-kpi-foot { font-size: .72rem; }
.groups-section { margin: 0 0 32px; }
.groups-section-heading, .group-panel-heading, .group-side-heading {
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
}
.groups-section-heading { margin-bottom: 13px; }
.groups-section-heading h2, .group-panel-heading h2, .group-side-heading h2 { margin: 0; font-size: 1.08rem; line-height: 1.35; letter-spacing: -.015em; }
.groups-section-heading p, .group-panel-heading p, .group-side-heading p { margin: 3px 0 0; color: var(--muted); font-size: .82rem; }
.groups-count, .group-panel-count, .group-request-count {
  display: inline-grid; place-items: center; min-width: 28px; height: 28px; padding: 0 8px;
  border-radius: 999px; background: var(--surface-subtle); color: var(--text-secondary); font-size: .78rem; font-weight: 700;
}
.group-directory-list { display: grid; gap: 9px; }
.group-directory-card, .group-discover-card {
  display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 15px 17px;
}
.group-card-main, .group-discover-main { display: flex; align-items: center; min-width: 0; gap: 12px; }
.group-card-mark, .group-empty-icon, .group-invite-icon {
  display: grid; place-items: center; flex: 0 0 40px; width: 40px; height: 40px;
  border-radius: 11px; color: var(--accent); background: var(--accent-soft);
}
.group-card-copy { min-width: 0; }
.group-card-copy h3 { overflow: hidden; margin: 0 0 5px; font-size: .94rem; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.group-card-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 7px 12px; color: var(--muted); font-size: .76rem; }
.group-empty-state { display: grid; justify-items: center; padding: 30px 18px; border: 1px dashed var(--border-strong); border-radius: var(--radius-lg); background: var(--surface); text-align: center; }
.group-empty-icon { margin-bottom: 10px; }
.group-empty-state h3 { margin: 0 0 4px; font-size: .98rem; }
.group-empty-state p { max-width: 410px; margin: 0 0 15px; color: var(--muted); font-size: .83rem; }
.discover-section { padding: 20px; border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface); box-shadow: var(--shadow-xs); }
.discover-section .groups-section-heading { margin-bottom: 15px; }
.group-search-wrap { position: relative; display: flex; align-items: center; max-width: 520px; margin-bottom: 14px; color: var(--muted); }
.group-search-wrap > svg { position: absolute; left: 12px; pointer-events: none; }
.group-search-wrap .form-input { padding-left: 39px; padding-right: 132px; }
.group-search-hint { position: absolute; right: 12px; color: #9ca3af; font-size: .7rem; pointer-events: none; }
.group-discover-list { display: grid; gap: 8px; }
.group-discover-card { padding: 12px 13px; border: 1px solid var(--border); border-radius: var(--radius-md); background: #fff; }
.group-discover-card .group-card-mark { width: 36px; height: 36px; flex-basis: 36px; }
.group-discover-card .group-card-copy h3 { font-size: .87rem; }
.group-discover-actions { display: flex; flex: 0 0 auto; justify-content: flex-end; }
.group-discover-empty { padding: 17px 12px; border-radius: var(--radius-sm); background: var(--bg); color: var(--muted); font-size: .82rem; text-align: center; }
.group-pending-badge { background: var(--amber-soft); color: var(--amber-text); }
.group-inline-error { margin: 0; padding: 8px 10px; border-radius: var(--radius-sm); background: var(--danger-soft); color: var(--danger); font-size: .82rem; }
.group-breadcrumb { display: flex; align-items: center; gap: 8px; margin: 1px 0 15px; color: var(--muted); font-size: .8rem; }
.group-breadcrumb a { color: var(--accent); font-weight: 600; }
.group-detail-header { align-items: flex-start; margin-bottom: 22px; }
.group-detail-title-wrap { display: flex; align-items: flex-start; min-width: 0; gap: 13px; }
.group-detail-mark { width: 44px; height: 44px; flex-basis: 44px; }
.group-detail-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 14px; margin-top: 8px; color: var(--muted); font-size: .79rem; }
.group-detail-actions { display: flex; align-items: center; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.group-detail-layout { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(280px, .86fr); align-items: start; gap: 17px; }
.group-materials-card, .group-side-card, .group-settings-card { min-width: 0; padding: 19px; }
.group-panel-heading { align-items: flex-start; padding-bottom: 16px; border-bottom: 1px solid var(--border); }
.group-panel-heading p { max-width: 580px; line-height: 1.5; }
.group-management-column { display: grid; gap: 12px; min-width: 0; }
.group-side-heading { align-items: flex-start; margin-bottom: 14px; }
.group-invite-icon { flex-basis: 34px; width: 34px; height: 34px; }
.group-code-box { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 8px 10px; min-width: 0; padding: 10px; border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--bg); }
.group-code-box > span { color: var(--muted); font-size: .74rem; }
.group-code-box code { min-width: 0; color: var(--text); font-size: .92rem; font-weight: 750; letter-spacing: .04em; line-height: 1.35; overflow-wrap: anywhere; word-break: break-word; }
.group-code-box .btn { white-space: nowrap; }
.group-invite-expiry { margin: 8px 0 12px; color: var(--muted); font-size: .74rem; }
.group-invite-buttons { display: flex; flex-wrap: wrap; gap: 7px; }
.group-hidden-url { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; }
.group-inline-status { display: block; min-height: 17px; margin-top: 6px; color: var(--emerald-text); font-size: .75rem; }
.group-people-list, .group-member-modal-list { display: grid; }
.group-person-row { display: flex; align-items: center; gap: 9px; min-width: 0; padding: 8px 0; border-top: 1px solid var(--border); }
.group-person-row:first-child { border-top: 0; }
.group-avatar { display: grid; place-items: center; flex: 0 0 30px; width: 30px; height: 30px; border-radius: 50%; background: #eff6ff; color: #1d4ed8; font-size: .68rem; font-weight: 750; }
.group-person-name { overflow: hidden; min-width: 0; flex: 1 1 auto; font-size: .8rem; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.group-person-role { flex: 0 0 auto; color: var(--muted); font-size: .7rem; }
.group-view-members { margin-top: 8px; }
.group-subject-block { padding-top: 17px; }
.group-subject-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 7px; }
.group-subject-heading h3 { min-width: 0; margin: 0; font-size: .84rem; font-weight: 700; }
.group-subject-heading > span { flex: 0 0 auto; color: var(--muted); font-size: .71rem; }
.group-material-list { display: grid; }
.group-material-row { display: grid; grid-template-columns: 38px minmax(0, 1fr) auto auto; align-items: center; gap: 11px; min-width: 0; padding: 12px 0; border-top: 1px solid var(--border); }
.group-file-mark { position: relative; display: grid; place-items: center; width: 36px; height: 38px; border: 1px solid #dbeafe; border-radius: 8px; color: var(--accent); background: #f8fbff; }
.group-file-mark span { position: absolute; bottom: 3px; max-width: 30px; overflow: hidden; color: var(--accent-text); font-size: .45rem; font-weight: 800; text-overflow: ellipsis; }
.group-material-copy { min-width: 0; }
.group-material-copy h4 { overflow: hidden; margin: 0; font-size: .82rem; font-weight: 620; text-overflow: ellipsis; white-space: nowrap; }
.group-material-copy p { margin: 3px 0 0; color: var(--muted); font-size: .72rem; }
.group-material-state { white-space: nowrap; }
.group-material-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 5px; }
.btn-quiet-danger { border: 1px solid transparent; border-radius: var(--radius-sm); background: transparent; color: var(--danger); font: inherit; font-weight: 600; cursor: pointer; }
.btn-quiet-danger:hover { border-color: #fecaca; background: var(--danger-soft); }
.group-material-empty { margin-top: 17px; background: var(--bg); }
.group-request-count { background: var(--amber-soft); color: var(--amber-text); }
.group-request-list { display: grid; }
.group-request-row { display: grid; grid-template-columns: 30px minmax(0, 1fr); gap: 9px; padding: 11px 0; border-top: 1px solid var(--border); }
.group-request-row:first-child { border-top: 0; }
.group-request-copy { min-width: 0; }
.group-request-copy strong, .group-request-copy small { display: block; }
.group-request-copy strong { overflow: hidden; font-size: .79rem; text-overflow: ellipsis; white-space: nowrap; }
.group-request-copy small { margin-top: 2px; color: var(--muted); font-size: .72rem; }
.group-request-actions { display: flex; grid-column: 2; gap: 6px; }
.group-settings-card { padding: 0; overflow: hidden; }
.group-settings-card summary { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 15px 17px; cursor: pointer; list-style: none; }
.group-settings-card summary::-webkit-details-marker { display: none; }
.group-settings-card summary::after { content: '+'; color: var(--muted); font-size: 1.15rem; }
.group-settings-card[open] summary::after { content: '−'; }
.group-settings-summary { font-size: .88rem; font-weight: 650; }
.group-settings-hint { margin-left: auto; color: var(--muted); font-size: .7rem; }
.group-settings-form { padding: 0 17px 17px; border-top: 1px solid var(--border); }
.group-toggle { display: flex; align-items: flex-start; gap: 9px; margin-top: 13px; cursor: pointer; }
.group-toggle input { margin-top: 3px; accent-color: var(--accent); }
.group-toggle strong, .group-toggle small { display: block; }
.group-toggle strong { font-size: .78rem; }
.group-toggle small { margin-top: 2px; color: var(--muted); font-size: .7rem; }
.group-settings-submit { display: flex; align-items: center; gap: 7px; margin-top: 15px; }
.group-members-dialog { width: min(540px, 100%); max-height: min(80vh, 680px); overflow: auto; }
.group-modal-subtitle { margin: 3px 0 0; color: var(--muted); font-size: .78rem; }
.group-member-modal-row { padding: 11px 2px; }
.group-person-name-wrap { display: block; min-width: 0; flex: 1; }
.group-person-name-wrap strong, .group-person-name-wrap small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.group-person-name-wrap strong { font-size: .81rem; }
.group-person-name-wrap small { margin-top: 2px; color: var(--muted); font-size: .71rem; }

/* LLM Connection */
.connect-page { max-width: 1040px; margin: 0 auto; }
.connect-page-header { margin: 2px 0 20px; }
.connect-eyebrow { margin-bottom: 5px; color: var(--accent-text); font-size: .73rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
.connect-page-header .hero-title { font-size: clamp(1.65rem, 3vw, 2rem); }
.connect-page-header .hero-sub { max-width: 650px; }
.connect-scope-card { display: grid; grid-template-columns: minmax(220px, .9fr) minmax(0, 1.3fr); gap: 18px; padding: 17px 19px; margin-bottom: 13px; }
.connect-scope-workspace { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.connect-workspace-main { display: flex; align-items: center; min-width: 0; gap: 10px; }
.connect-workspace-icon { display: grid; place-items: center; flex: 0 0 36px; width: 36px; height: 36px; border-radius: 10px; background: var(--accent-soft); color: var(--accent); }
.connect-field-label { display: block; color: var(--muted); font-size: .71rem; }
.connect-workspace-main strong, .connect-scope-description > strong { display: block; margin-top: 2px; font-size: .84rem; }
.connect-workspace-meta { display: flex; align-items: center; gap: 6px; }
.connect-scope-description { padding-left: 17px; border-left: 1px solid var(--border); }
.connect-scope-description p { margin: 4px 0 0; color: var(--muted); font-size: .76rem; line-height: 1.5; }
.connect-url-card { padding: 17px 19px; margin-bottom: 16px; }
.connect-url-heading, .connect-provider-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.connect-url-heading h2, .connect-provider-heading h2 { margin: 0; font-size: .98rem; letter-spacing: -.01em; }
.connect-url-heading p, .connect-provider-heading p { margin: 3px 0 0; color: var(--muted); font-size: .76rem; }
.connect-url-secure { padding: 4px 8px; border-radius: 999px; background: var(--emerald-soft); color: var(--emerald-text); font-size: .68rem; font-weight: 650; }
.connect-url-control { display: flex; align-items: center; gap: 9px; margin-top: 13px; }
.connect-url-control code { min-width: 0; flex: 1; overflow-wrap: anywhere; padding: 10px 12px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--bg); color: var(--text-secondary); font-size: .83rem; }
.connect-url-control .btn { flex: 0 0 auto; }
.connect-copy-status { min-width: 42px; color: var(--emerald-text); font-size: .74rem; }
.connect-copy-status.is-error { color: var(--danger); }
.local-copy-button { transition: background .16s ease, border-color .16s ease, color .16s ease, transform .16s ease; }
.local-copy-button.is-copied { border-color: #a7f3d0; background: #ecfdf5; color: #047857; }
.local-copy-button.copy-failed { border-color: #fecaca; color: #b91c1c; }
.local-pair-code { display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: 16px 18px; margin: 14px 0; border: 1px solid #dbe3f2; border-radius: var(--radius-md); background: linear-gradient(120deg, #f3f5ff, #f8faff 68%, #f2f7ff); }
.local-pair-code-main { display: grid; justify-items: start; gap: 6px; min-width: 0; }
.local-pair-code-label { color: #59657c; font-size: .68rem; font-weight: 750; letter-spacing: .09em; text-transform: uppercase; }
.local-pair-code-main code { display: inline-block; padding: 7px 11px; border: 1px solid #252f4b; border-radius: 8px; background: #17213b; color: #f8fafc; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 1.12rem; font-weight: 700; letter-spacing: .16em; }
.local-pair-code-expiry { color: #67748b; font-size: .73rem; }
.local-pair-code-actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.connect-provider-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 13px; align-items: start; }
.connect-provider-card { min-width: 0; padding: 17px 18px; }
.connect-provider-heading { justify-content: flex-start; }
.connect-provider-icon { display: grid; place-items: center; flex: 0 0 36px; width: 36px; height: 36px; border: 1px solid var(--border); border-radius: 10px; background: #fff; color: var(--text); font-size: .9rem; font-weight: 750; }
.connect-chatgpt-icon { color: #0f766e; background: #f0fdfa; }
.connect-claude-icon { color: #b45309; background: #fffbeb; }
.connect-auth-list { display: grid; gap: 7px; margin-top: 14px; }
.connect-status { display: inline-flex; align-items: center; gap: 6px; width: fit-content; color: var(--muted); font-size: .71rem; font-weight: 650; }
.connect-status-dot { width: 7px; height: 7px; border-radius: 50%; background: #9ca3af; }
.connect-status-idle { margin-top: 11px; }
.connect-status-active { padding: 3px 7px; border-radius: 999px; background: var(--emerald-soft); color: var(--emerald-text); }
.connect-status-active .connect-status-dot { background: #10b981; }
.connect-authorization-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: #fbfcfe; }
.connect-auth-main { display: grid; justify-items: start; min-width: 0; gap: 4px; }
.connect-auth-main > strong { max-width: 100%; overflow: hidden; font-size: .76rem; text-overflow: ellipsis; white-space: nowrap; }
.connect-auth-scope { max-width: 100%; overflow: hidden; color: var(--muted); font-size: .7rem; text-overflow: ellipsis; white-space: nowrap; }
.connect-revoke { flex: 0 0 auto; }
.connect-revoke-error { color: var(--danger); font-size: .72rem; }
.connect-steps { display: grid; gap: 0; margin: 15px 0 0; padding: 0; list-style: none; }
.connect-steps li { display: grid; grid-template-columns: 23px minmax(0, 1fr); gap: 9px; padding: 10px 0; border-top: 1px solid var(--border); }
.connect-steps li > span { display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; background: var(--accent-soft); color: var(--accent-text); font-size: .68rem; font-weight: 750; }
.connect-steps li strong { display: block; font-size: .77rem; font-weight: 650; }
.connect-steps details { margin-top: 3px; }
.connect-steps summary { width: fit-content; color: var(--accent-text); font-size: .71rem; cursor: pointer; }
.connect-steps details p { margin: 5px 0 0; color: var(--muted); font-size: .73rem; line-height: 1.5; }
.connect-other-card { margin-top: 13px; }
.connect-troubleshooting { margin-top: 13px; padding: 0 17px; }
.connect-troubleshooting summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 0; cursor: pointer; list-style: none; }
.connect-troubleshooting summary::-webkit-details-marker { display: none; }
.connect-troubleshooting summary::after { content: '+'; color: var(--muted); font-size: 1.1rem; }
.connect-troubleshooting[open] summary::after { content: '−'; }
.connect-troubleshooting summary strong, .connect-troubleshooting summary small { display: block; }
.connect-troubleshooting summary strong { font-size: .83rem; }
.connect-troubleshooting summary small { margin-top: 2px; color: var(--muted); font-size: .72rem; }
.connect-troubleshooting ul { margin: 0; padding: 0 0 14px 18px; color: var(--muted); font-size: .75rem; line-height: 1.65; }
.connect-troubleshooting li + li { margin-top: 3px; }
.connect-tabs { display: inline-flex; gap: 6px; margin: 0 0 16px; padding: 4px; border: 1px solid var(--border); border-radius: 10px; background: #fff; }
.connect-tab { padding: 7px 14px; border: 0; border-radius: 7px; background: transparent; color: var(--muted); font: inherit; font-size: .8rem; font-weight: 650; cursor: pointer; transition: background .15s ease, color .15s ease; }
.connect-tab:hover { color: var(--text); }
.connect-tab.is-active { background: var(--accent-soft); color: var(--accent-text); }
.connect-tab-panel[hidden] { display: none; }
.connect-guide-card { padding: 19px 21px; }
.connect-guide-card h2 { margin: 0 0 4px; font-size: 1rem; }
.connect-guide-intro { margin: 0 0 16px; color: var(--muted); font-size: .8rem; }
.connect-guide-steps { display: grid; gap: 18px; }
.connect-guide-step { display: grid; grid-template-columns: 28px minmax(0, 1fr); gap: 12px; padding-top: 16px; border-top: 1px solid var(--border); }
.connect-guide-step:first-child { padding-top: 0; border-top: 0; }
.connect-guide-num { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; background: var(--accent-soft); color: var(--accent-text); font-size: .78rem; font-weight: 750; }
.connect-guide-step h3 { margin: 2px 0 6px; font-size: .88rem; }
.connect-guide-step p, .connect-guide-step ul { margin: 0 0 10px; color: var(--muted); font-size: .79rem; line-height: 1.55; }
.connect-guide-step ul { padding-left: 18px; }
.connect-guide-shot { display: block; width: min(100%, 460px); height: auto; margin-top: 8px; border: 1px solid var(--border); border-radius: var(--radius-md); box-shadow: 0 6px 18px rgba(15, 23, 42, .08); }
.bg-jobs-banner { margin-bottom: 14px; padding: 12px 16px; border: 1px solid #bfdbfe; border-radius: var(--radius-md); background: #eff6ff; color: #1e3a8a; }
.bg-jobs-banner.is-done { border-color: #a7f3d0; background: #ecfdf5; color: #065f46; }
.bg-jobs-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: .84rem; font-weight: 600; }
.bg-jobs-meta { margin-top: 3px; font-size: .77rem; color: #3b82f6; }
.bg-jobs-banner.is-done .bg-jobs-meta { color: #047857; }
.bg-jobs-track { height: 7px; margin-top: 8px; border-radius: 999px; background: rgba(37, 99, 235, .15); overflow: hidden; }
.bg-jobs-fill { height: 100%; border-radius: 999px; background: var(--accent); transition: width .35s ease; }
.bg-jobs-banner.is-done .bg-jobs-fill { background: #10b981; }

/* Personal Library share modal */
.share-personal-dialog { width: min(600px, 100%); max-height: min(86vh, 760px); overflow: hidden; display: flex; flex-direction: column; }
.share-personal-intro { margin: 0 0 13px; color: var(--muted); font-size: .84rem; }
.share-personal-privacy { display: flex; align-items: flex-start; gap: 8px; margin: 0 0 14px; padding: 10px 11px; border: 1px solid #bfdbfe; border-radius: var(--radius-sm); background: #eff6ff; color: #1e40af; font-size: .77rem; }
.share-personal-search { position: relative; margin-bottom: 9px; color: var(--muted); }
.share-personal-search svg { position: absolute; top: 10px; left: 11px; pointer-events: none; }
.share-personal-search .form-input { padding-left: 36px; }
.share-personal-list { min-height: 100px; max-height: min(43vh, 360px); overflow: auto; border: 1px solid var(--border); border-radius: var(--radius-md); }
.share-subject-row { border-bottom: 1px solid var(--border); }
.share-subject-row:last-child { border-bottom: 0; }
.share-subject-heading { display: flex; align-items: center; gap: 9px; padding: 11px 12px; }
.share-subject-heading label { display: flex; align-items: center; min-width: 0; flex: 1; gap: 9px; cursor: pointer; }
.share-subject-heading input, .share-document-row input { accent-color: var(--accent); }
.share-subject-title { overflow: hidden; font-size: .82rem; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.share-subject-toggle { display: inline-flex; align-items: center; gap: 5px; border: 0; background: transparent; color: var(--accent-text); font: inherit; font-size: .74rem; font-weight: 600; cursor: pointer; }
.share-document-list { display: none; padding: 0 12px 8px 36px; }
.share-document-list.open { display: block; }
.share-document-row { display: flex; align-items: center; gap: 8px; min-height: 34px; color: var(--text-secondary); font-size: .76rem; }
.share-document-row span:first-of-type { min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.share-document-row.is-shared { color: #9ca3af; }
.share-document-status { flex: 0 0 auto; color: var(--emerald-text); font-size: .67rem; font-weight: 600; }
.share-document-status.needs-approval { color: var(--amber-text); }
.share-personal-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.share-personal-actions .status-msg { margin-left: 0; }
.share-approval-note { margin: 9px 0 0; color: var(--muted); font-size: .74rem; }

@media (max-width: 900px) {
  .groups-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .group-detail-layout { grid-template-columns: minmax(0, 1.4fr) minmax(250px, .9fr); }
  .group-material-row { grid-template-columns: 38px minmax(0, 1fr) auto; }
  .group-material-state { grid-column: 2; grid-row: 2; }
  .group-material-actions { grid-column: 3; grid-row: 1 / span 2; }
}
@media (max-width: 760px) {
  .connect-scope-card { grid-template-columns: 1fr; gap: 12px; }
  .connect-scope-description { padding: 12px 0 0; border-top: 1px solid var(--border); border-left: 0; }
  .connect-provider-grid { grid-template-columns: 1fr; }
  .connect-url-control { flex-wrap: wrap; }
  .connect-url-control code { flex-basis: 100%; }
  .local-pair-code { align-items: flex-start; flex-direction: column; }
}
@media (max-width: 700px) {
  .groups-page-header, .group-detail-header { align-items: flex-start; flex-direction: column; }
  .groups-primary-actions, .group-detail-actions { width: 100%; justify-content: flex-start; }
  .groups-primary-actions .btn, .group-detail-actions .btn { flex: 1 1 auto; }
  .group-detail-layout { grid-template-columns: 1fr; }
  .group-management-column { grid-row: auto; }
}
@media (max-width: 520px) {
  .group-code-box { grid-template-columns: minmax(0, 1fr) auto; }
  .group-code-box > span { grid-column: 1 / -1; }
  .groups-kpis { gap: 9px; }
  .group-kpi { padding: 13px; }
  .group-kpi strong { font-size: 1.35rem; }
  .group-directory-card, .group-discover-card { align-items: flex-start; flex-direction: column; }
  .group-directory-card > .btn, .group-discover-actions { align-self: flex-end; }
  .discover-section { padding: 14px; }
  .group-search-wrap .form-input { padding-right: 11px; }
  .group-search-hint { display: none; }
  .group-detail-actions { display: grid; grid-template-columns: 1fr 1fr; }
  .group-detail-actions .btn:first-child { grid-column: 1 / -1; }
  .group-materials-card, .group-side-card { padding: 14px; }
  .group-material-row { grid-template-columns: 34px minmax(0, 1fr); gap: 8px; }
  .group-file-mark { width: 32px; height: 36px; }
  .group-material-copy h4 { white-space: normal; }
  .group-material-state { grid-column: 2; grid-row: auto; }
  .group-material-actions { grid-column: 2; grid-row: auto; justify-content: flex-start; }
  .group-request-actions { flex-wrap: wrap; }
  .group-members-dialog { padding: 16px; }
  .group-person-role { font-size: .66rem; }
  .share-personal-dialog { padding: 16px; }
  .share-personal-actions > .btn { flex: 1 1 auto; }
}

@media (max-width: 980px) {
  .sidebar {
    position: fixed;
    left: -260px;
    z-index: 50;
    transition: left 0.18s ease;
  }
  .sidebar.open { left: 0; }
  .mobile-menu-btn { display: inline-flex; }
  .kpi-strip { grid-template-columns: repeat(2, 1fr); }
  .kpi-cell { border-bottom: 1px solid var(--border); }
  .slide-split { grid-template-columns: 1fr; }
}
@media (max-width: 600px) {
  .kpi-strip { grid-template-columns: 1fr; }
  .content-wrap { padding: 18px 16px 40px; }
  .topbar { padding: 0 14px; }
}
"""
