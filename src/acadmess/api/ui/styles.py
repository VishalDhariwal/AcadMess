"""Shared light-mode SaaS design system CSS tokens and layout rules."""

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
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: var(--accent-soft);
  color: var(--accent);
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
