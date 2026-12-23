"""Minimalist editorial CSS design system matching the Acadmess landing page."""

# ruff: noqa: E501

APP_CSS = """
:root {
  --bg: #ffffff;
  --surface: #ffffff;
  --surface-subtle: #f8fafc;
  --lavender: #f6f4ff;
  --lavender-deep: #f3efff;
  --ink: #0f172a;
  --text: #0f172a;
  --text-secondary: #334155;
  --muted: #475569;
  --line: #e2e8f0;
  --border: #e2e8f0;
  --border-strong: #cbd5e1;
  --accent: #2563eb;
  --accent-hover: #1d4ed8;
  --accent-soft: #eef2ff;
  --accent-text: #1d4ed8;
  --violet: #7c3aed;
  --emerald-soft: #ecfdf5;
  --emerald-text: #047857;
  --amber-soft: #fffbeb;
  --amber-text: #b45309;
  --purple-soft: #f5f3ff;
  --purple-text: #6d28d9;
  --danger: #dc2626;
  --danger-soft: #fef2f2;
  --radius-sm: 10px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --radius-xl: 20px;
  --shadow-xs: 0 1px 2px rgba(15, 23, 42, 0.04);
  --shadow-md: 0 12px 30px rgba(15, 23, 42, 0.06);
  --shadow-lg: 0 20px 50px rgba(15, 23, 42, 0.14);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
  color: var(--text);
  background:
    radial-gradient(circle at 84% -6%, rgba(124, 58, 237, 0.06), transparent 34%),
    radial-gradient(circle at 14% 0%, rgba(37, 99, 235, 0.05), transparent 30%),
    var(--bg);
  -webkit-font-smoothing: antialiased;
  line-height: 1.5;
}
a { color: inherit; text-decoration: none; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {
  outline: 2px solid #93c5fd;
  outline-offset: 2px;
}

/* App Shell & Frosted Topbar */
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.app-topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  background: rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border);
}
.app-topbar-inner {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 28px;
  height: 64px;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 16px;
}
.topbar-brand-group {
  display: flex;
  align-items: center;
  min-width: 0;
  justify-self: start;
}
.brand-row {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-weight: 800;
  font-size: 1.05rem;
  letter-spacing: -0.02em;
  color: var(--ink);
  white-space: nowrap;
}
.brand-logo-img {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  object-fit: cover;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.14);
}
.app-nav {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  justify-self: center;
}
.nav-link {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 7px 12px;
  border-radius: 999px;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--muted);
  transition: background 0.14s ease, color 0.14s ease;
  white-space: nowrap;
}
.nav-link:hover {
  background: var(--surface-subtle);
  color: var(--ink);
}
.nav-link.active {
  background: var(--lavender);
  color: var(--accent-text);
}
.topbar-right {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  position: relative;
  justify-self: end;
}
.search-shell {
  position: relative;
  display: flex;
  align-items: center;
  width: 230px;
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
  padding: 7px 42px 7px 33px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface-subtle);
  font: inherit;
  font-size: 0.84rem;
  color: var(--text);
  transition: border-color 0.14s ease, background 0.14s ease, width 0.18s ease;
}
.search-shell input:focus {
  outline: none;
  border-color: var(--accent);
  background: var(--surface);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
}
.kbd-hint {
  position: absolute;
  right: 9px;
  font-size: 0.68rem;
  font-weight: 600;
  color: var(--muted);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 1px 6px;
  pointer-events: none;
}
.icon-btn {
  position: relative;
  width: 36px;
  height: 36px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background 0.14s ease, border-color 0.14s ease;
}
.icon-btn:hover {
  background: var(--surface-subtle);
  border-color: var(--border-strong);
  color: var(--ink);
}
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

.popover {
  position: absolute;
  top: 46px;
  right: 0;
  width: 300px;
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
  max-width: 1400px;
  margin: 0 auto;
  padding: 26px 28px 56px;
}

/* Hero, Buttons & Cards */
.hero-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 22px;
}
.hero-title {
  margin: 0 0 4px;
  font-size: clamp(1.55rem, 2.5vw, 1.95rem);
  font-weight: 800;
  letter-spacing: -0.03em;
  color: var(--ink);
}
.hero-sub {
  margin: 0;
  color: var(--muted);
  font-size: 0.94rem;
}
.cta-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 8px 15px;
  border-radius: 10px;
  font: inherit;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: transform 0.14s ease, background 0.14s ease, border-color 0.14s ease, box-shadow 0.14s ease;
  white-space: nowrap;
}
.btn:hover { transform: translateY(-1px); }
.btn:active { transform: translateY(0); }
.btn-primary {
  background: var(--ink);
  color: #fff;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.12);
}
.btn-primary:hover { background: #1e293b; }
.btn-outline {
  background: var(--surface);
  color: var(--ink);
  border-color: var(--border);
  box-shadow: var(--shadow-xs);
}
.btn-outline:hover { background: var(--surface-subtle); border-color: var(--border-strong); }
.btn-danger { background: var(--danger); color: #fff; }
.btn-sm { padding: 6px 12px; font-size: 0.79rem; }
.btn-quiet-danger {
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--danger);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.btn-quiet-danger:hover { border-color: #fecaca; background: var(--danger-soft); }

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
}
.card-pad { padding: 22px; margin-bottom: 20px; }

/* Library Stat Cards */
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 28px;
}
.stat-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 18px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
}
.stat-card-value {
  font-size: 1.35rem;
  font-weight: 800;
  letter-spacing: -0.03em;
  line-height: 1.15;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.stat-card-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--muted);
  margin-top: 2px;
}
@media (max-width: 860px) {
  .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 500px) {
  .stat-grid { grid-template-columns: 1fr; }
}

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

/* Section Header & Subject Grid */
.section-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.section-title {
  margin: 0;
  font-size: 1.08rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--ink);
}
.text-action {
  background: transparent;
  border: 0;
  color: var(--accent);
  font: inherit;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.text-action:hover { text-decoration: underline; }

.subject-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 16px;
  margin-bottom: 28px;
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
  gap: 12px;
  transition: border-color 0.14s ease, box-shadow 0.14s ease, transform 0.14s ease;
}
.subject-card:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow-md);
  transform: translateY(-1px);
}
.subj-top { display: flex; align-items: flex-start; gap: 13px; }
.subj-title { margin: 0 0 2px; font-size: 0.98rem; font-weight: 700; color: var(--ink); }
.subj-meta { font-size: 0.81rem; color: var(--muted); }
.subj-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid #f1f5f9;
}
.subj-publish-control {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 0.77rem;
  color: var(--muted);
}
.subj-publish-control .status-msg { margin: 0; }
.subj-publish-control .text-action:disabled { opacity: 0.6; cursor: wait; }

/* Materials Table & Pagination */
.table-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.seg-pills {
  display: inline-flex;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 3px;
  gap: 2px;
}
.seg-pill {
  border: 0;
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 5px 12px;
  border-radius: 999px;
  cursor: pointer;
}
.seg-pill.active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}
.inline-search {
  width: 220px;
  padding: 6px 12px 6px 32px;
  border: 1px solid var(--border);
  border-radius: 999px;
  font: inherit;
  font-size: 0.84rem;
  background: var(--surface-subtle);
  color: var(--text);
}
.inline-search:focus {
  outline: none;
  border-color: var(--accent);
  background: var(--surface);
}
table.data-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
table.data-table th {
  text-align: left;
  padding: 11px 14px;
  font-size: 0.75rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
  background: var(--surface-subtle);
  border-bottom: 1px solid var(--border);
}
table.data-table td {
  padding: 13px 14px;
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
  font-size: 0.74rem;
  font-weight: 600;
  background: var(--surface-subtle);
  color: var(--text-secondary);
}
.badge.pub { background: var(--emerald-soft); color: var(--emerald-text); }
.badge.draft { background: var(--amber-soft); color: var(--amber-text); }
.badge.type { background: var(--accent-soft); color: var(--accent-text); }
.badge.ver { background: #f1f5f9; color: var(--ink); font-family: ui-monospace, monospace; }
.file-badge {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  font-size: 0.64rem;
  font-weight: 800;
  flex-shrink: 0;
}
.file-pdf { background: #fee2e2; color: #b91c1c; }
.file-pptx { background: #ffedd5; color: #c2410c; }
.file-docx { background: #dbeafe; color: #1d4ed8; }
.file-ipynb { background: #f3e8ff; color: #6d28d9; }
.file-img { background: #dcfce7; color: #15803d; }
.quick-flow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 999px;
  background: var(--lavender);
  border: 1px solid #e9e4ff;
  font-size: 0.78rem;
  font-weight: 650;
  color: var(--accent-text);
}
.row-menu-wrap { position: relative; display: inline-block; }
.row-menu-pop {
  position: absolute;
  right: 0;
  top: 34px;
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

.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-top: 16px;
  margin-top: 8px;
  border-top: 1px solid var(--border);
}
.pagination-meta {
  font-size: 0.82rem;
  color: var(--muted);
}
.pagination-controls {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.page-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 32px;
  height: 32px;
  padding: 0 11px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink);
  font-size: 0.81rem;
  font-weight: 600;
  cursor: pointer;
}
.page-btn:hover { background: var(--surface-subtle); border-color: var(--border-strong); }
.page-btn.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.page-btn.disabled {
  opacity: 0.45;
  pointer-events: none;
}

/* Forms & Modals */
.form-label {
  display: block;
  font-size: 0.81rem;
  font-weight: 600;
  color: var(--text-secondary);
  margin: 10px 0 5px;
}
.form-input, .form-select, .form-textarea {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font: inherit;
  font-size: 0.88rem;
  background: var(--surface);
  color: var(--text);
}
.form-input:focus, .form-select:focus, .form-textarea:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
}
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(3px);
  display: none;
  place-items: center;
  padding: 18px;
  z-index: 60;
}
.modal-backdrop.open { display: grid; }
.modal-card {
  width: 100%;
  max-width: 600px;
  max-height: 90vh;
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-lg);
  padding: 24px;
}
.modal-hdr {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}
.modal-title { margin: 0; font-size: 1.12rem; font-weight: 800; letter-spacing: -0.02em; }
.dropzone {
  border: 1.5px dashed var(--border-strong);
  border-radius: var(--radius-lg);
  background: var(--lavender);
  padding: 22px 18px;
  text-align: center;
  cursor: pointer;
  transition: border-color 0.14s ease, background 0.14s ease;
}
.dropzone:hover, .dropzone.dragover {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.dropzone input[type="file"] { display: none; }
.upload-options-row {
  margin-top: 14px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.opt-pill {
  position: relative;
  display: inline-flex;
  cursor: pointer;
}
.opt-pill-input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
  pointer-events: none;
}
.opt-pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 13px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-subtle);
  color: var(--text-secondary);
  font-size: 0.83rem;
  font-weight: 600;
  transition: background 0.14s ease, border-color 0.14s ease, color 0.14s ease;
  user-select: none;
}
.opt-pill-btn::before {
  content: '';
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--border-strong);
  transition: background 0.14s ease;
}
.opt-pill:hover .opt-pill-btn {
  border-color: var(--border-strong);
  background: var(--surface);
  color: var(--ink);
}
.opt-pill-input:checked + .opt-pill-btn {
  border-color: var(--accent);
  background: var(--lavender);
  color: var(--accent-text);
}
.opt-pill-input:checked + .opt-pill-btn::before {
  background: var(--accent);
}
.opt-pill-input:disabled + .opt-pill-btn {
  opacity: 0.45;
  cursor: not-allowed;
}
.opt-pill-tip {
  position: absolute;
  left: 0;
  bottom: calc(100% + 8px);
  width: 240px;
  padding: 9px 11px;
  border-radius: 10px;
  background: var(--ink);
  color: #f8fafc;
  font-size: 0.76rem;
  font-weight: 500;
  line-height: 1.45;
  box-shadow: var(--shadow-lg);
  opacity: 0;
  visibility: hidden;
  transform: translateY(4px);
  transition: opacity 0.14s ease, transform 0.14s ease, visibility 0.14s ease;
  pointer-events: none;
  z-index: 70;
}
.opt-pill:hover .opt-pill-tip {
  opacity: 1;
  visibility: visible;
  transform: translateY(0);
}
.hint-banner {
  background: var(--lavender);
  border: 1px solid #e9e4ff;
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
.slide-img { width: 100%; border: 1px solid var(--border); border-radius: var(--radius-md); }
.crop-img { max-width: 100%; max-height: 220px; border: 1px solid var(--border); border-radius: 8px; }
pre.code-block {
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 12px;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 0.84rem;
}

/* Connect AI & Visual Guide */
.connect-page { width: 100%; }
.connect-page-header { margin-bottom: 20px; }
.connect-tabs {
  display: inline-flex;
  gap: 6px;
  margin: 0 0 18px;
  padding: 4px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface-subtle);
}
.connect-tab {
  padding: 7px 16px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-size: 0.83rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.14s ease, color 0.14s ease;
}
.connect-tab:hover { color: var(--ink); }
.connect-tab.is-active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}
.connect-tab-panel[hidden] { display: none; }

.connect-url-card { padding: 20px 22px; margin-bottom: 16px; }
.connect-url-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.connect-url-heading h2 { margin: 0; font-size: 1rem; font-weight: 700; }
.connect-url-heading p { margin: 3px 0 0; color: var(--muted); font-size: 0.82rem; }
.connect-url-secure {
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--emerald-soft);
  color: var(--emerald-text);
  font-size: 0.72rem;
  font-weight: 650;
}
.connect-url-control {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: 13px;
}
.connect-url-control code {
  min-width: 0;
  flex: 1;
  overflow-wrap: anywhere;
  padding: 10px 13px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  color: var(--text-secondary);
  font-size: 0.84rem;
}
.connect-copy-status { min-width: 44px; color: var(--emerald-text); font-size: 0.76rem; font-weight: 600; }
.connect-copy-status.is-error { color: var(--danger); }
.local-copy-button.is-copied { border-color: #a7f3d0; background: #ecfdf5; color: #047857; }
.local-copy-button.copy-failed { border-color: #fecaca; color: #b91c1c; }

.local-pair-code {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 18px;
  margin: 14px 0 0;
  border: 1px solid #e0dcff;
  border-radius: var(--radius-md);
  background: linear-gradient(120deg, #f6f4ff, #f8faff 68%, #eef4ff);
}
.local-pair-code-main { display: grid; justify-items: start; gap: 5px; min-width: 0; }
.local-pair-code-label {
  color: #59657c;
  font-size: 0.69rem;
  font-weight: 750;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.local-pair-code-main code {
  display: inline-block;
  padding: 7px 12px;
  border: 1px solid #1e293b;
  border-radius: 9px;
  background: #0f172a;
  color: #f8fafc;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 1.12rem;
  font-weight: 700;
  letter-spacing: 0.16em;
}
.local-pair-code-expiry { color: var(--muted); font-size: 0.76rem; }
.local-pair-code-actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }

.connect-provider-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  align-items: start;
}
.connect-provider-card { min-width: 0; padding: 20px; }
.connect-provider-heading { display: flex; align-items: center; gap: 12px; }
.connect-provider-heading h2 { margin: 0; font-size: 0.98rem; }
.connect-provider-heading p { margin: 2px 0 0; color: var(--muted); font-size: 0.78rem; }
.connect-provider-icon {
  display: grid;
  place-items: center;
  flex: 0 0 38px;
  width: 38px;
  height: 38px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: #fff;
  font-size: 0.95rem;
  font-weight: 800;
}
.connect-chatgpt-icon { color: #0f766e; background: #f0fdfa; }
.connect-claude-icon { color: #b45309; background: #fffbeb; }
.connect-auth-list { display: grid; gap: 8px; margin-top: 14px; }
.connect-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: fit-content;
  color: var(--muted);
  font-size: 0.73rem;
  font-weight: 650;
}
.connect-status-dot { width: 7px; height: 7px; border-radius: 50%; background: #94a3b8; }
.connect-status-idle { margin-top: 12px; }
.connect-status-active {
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--emerald-soft);
  color: var(--emerald-text);
}
.connect-status-active .connect-status-dot { background: #10b981; }
.connect-authorization-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
}
.connect-auth-main { display: grid; justify-items: start; min-width: 0; gap: 3px; }
.connect-auth-main > strong {
  max-width: 100%;
  overflow: hidden;
  font-size: 0.79rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.connect-auth-scope {
  max-width: 100%;
  overflow: hidden;
  color: var(--muted);
  font-size: 0.72rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.connect-revoke { flex: 0 0 auto; }
.connect-revoke-error { color: var(--danger); font-size: 0.74rem; }

.connect-troubleshooting { margin-top: 16px; padding: 0 20px; }
.connect-troubleshooting summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 15px 0;
  cursor: pointer;
  list-style: none;
}
.connect-troubleshooting summary::-webkit-details-marker { display: none; }
.connect-troubleshooting summary::after { content: '+'; color: var(--muted); font-size: 1.15rem; }
.connect-troubleshooting[open] summary::after { content: '−'; }
.connect-troubleshooting summary strong { display: block; font-size: 0.88rem; }
.connect-troubleshooting summary small { display: block; margin-top: 2px; color: var(--muted); font-size: 0.76rem; }
.connect-troubleshooting ul { margin: 0; padding: 0 0 16px 18px; color: var(--muted); font-size: 0.8rem; line-height: 1.65; }

/* Visual ChatGPT Guide */
.connect-guide-card { padding: 24px; }
.connect-guide-card h2 { margin: 0 0 4px; font-size: 1.12rem; font-weight: 800; }
.connect-guide-intro { margin: 0 0 20px; color: var(--muted); font-size: 0.88rem; }
.connect-guide-steps { display: grid; gap: 18px; }
.connect-guide-step {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  gap: 14px;
  padding: 18px;
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  background: var(--surface-subtle);
}
.connect-guide-num {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--lavender-deep);
  color: var(--violet);
  font-size: 0.84rem;
  font-weight: 800;
}
.connect-guide-step h3 { margin: 2px 0 6px; font-size: 0.95rem; font-weight: 700; color: var(--ink); }
.connect-guide-step p, .connect-guide-step ul {
  margin: 0 0 10px;
  color: var(--muted);
  font-size: 0.84rem;
  line-height: 1.6;
}
.connect-guide-step ul { padding-left: 18px; }
.guide-inline-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 6px;
  margin-bottom: 10px;
  padding: 7px 10px 7px 12px;
  border: 1px solid #ddd6fe;
  border-radius: 999px;
  background: var(--surface);
  font-size: 0.8rem;
}
.guide-inline-chip code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--ink);
  font-weight: 600;
}
.connect-guide-shot {
  display: block;
  width: min(100%, 480px);
  height: auto;
  margin-top: 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-md);
  cursor: zoom-in;
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.connect-guide-shot:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-lg);
}

/* Lightbox */
.lightbox-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.78);
  backdrop-filter: blur(4px);
  display: none;
  place-items: center;
  padding: 24px;
  z-index: 80;
  cursor: zoom-out;
}
.lightbox-backdrop.open { display: grid; }
.lightbox-img {
  max-width: min(94vw, 1080px);
  max-height: 88vh;
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  background: #fff;
}

/* Background Jobs Banner */
.bg-jobs-banner {
  margin-bottom: 18px;
  padding: 13px 16px;
  border: 1px solid #e5e7eb;
  border-radius: var(--radius-md);
  background: #ffffff;
  box-shadow: 0 2px 12px rgba(15, 23, 42, 0.04);
  color: var(--ink);
}
.bg-jobs-banner.is-done {
  border-color: #a7f3d0;
  background: #f0fdf4;
  color: #065f46;
}
.bg-jobs-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 0.88rem;
  font-weight: 650;
}
.bg-jobs-meta {
  margin-top: 3px;
  font-size: 0.8rem;
  color: var(--muted);
}
.bg-jobs-banner.is-done .bg-jobs-meta { color: #047857; }
.bg-jobs-track {
  height: 6px;
  margin-top: 9px;
  border-radius: 999px;
  background: #eef2ff;
  overflow: hidden;
}
.bg-jobs-fill {
  position: relative;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--accent), var(--violet));
  transition: width 0.45s cubic-bezier(0.22, 1, 0.36, 1);
  overflow: hidden;
}
.bg-jobs-fill::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.45) 50%, transparent 100%);
  animation: progressShimmer 1.4s ease-in-out infinite;
}
.bg-jobs-banner.is-done .bg-jobs-fill { background: #10b981; }
.bg-jobs-banner.is-done .bg-jobs-fill::after { animation: none; }
.bg-jobs-fill.is-indeterminate {
  width: 45% !important;
  animation: progressSlide 1.35s ease-in-out infinite;
}
@keyframes progressShimmer {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}
@keyframes progressSlide {
  0% { transform: translateX(-110%); }
  100% { transform: translateX(240%); }
}

@media (max-width: 860px) {
  .app-topbar-inner { padding: 0 16px; gap: 10px; }
  .search-shell { width: 170px; }
  .kbd-hint { display: none; }
  .connect-provider-grid { grid-template-columns: 1fr; }
  .slide-split { grid-template-columns: 1fr; }
}
@media (max-width: 680px) {
  .app-topbar-inner {
    height: auto;
    padding: 10px 14px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
  }
  .topbar-brand-group { width: auto; }
  .app-nav { order: 3; width: 100%; justify-content: center; }
  .topbar-right { width: auto; flex: 1; justify-content: flex-end; }
  .search-shell { flex: 1; max-width: 240px; }
  .content-wrap { padding: 20px 16px 48px; }
  .local-pair-code { flex-direction: column; align-items: flex-start; }
  .connect-url-control { flex-wrap: wrap; }
  .connect-url-control code { flex-basis: 100%; }
}
"""

UI_CSS = APP_CSS

