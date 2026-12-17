"""Standalone responsive styles for the public Acadmess landing page."""

# The long lines below are CSS declarations kept together for the embedded stylesheet.
# ruff: noqa: E501

LANDING_STYLES = r"""
:root {
  color-scheme: light;
  --ink: #0f172a;
  --muted: #475569;
  --line: #e2e8f0;
  --blue: #2563eb;
  --violet: #7c3aed;
  --lavender: #f6f4ff;
  --lavender-deep: #f3efff;
  --white: #fff;
  --shadow: 0 28px 80px rgba(45, 35, 90, .13), 0 4px 14px rgba(15, 23, 42, .06);
  --section-space: clamp(72px, 9vw, 124px);
  --motion-duration: 680ms;
  --motion-ease: cubic-bezier(.2, .72, .24, 1);
  --motion-distance: 22px;
  --reveal-delay: 0ms;
}
*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 92px; }
body {
  margin: 0; background: var(--white); color: var(--ink);
  font: 16px/1.65 Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: inherit; text-decoration: none; }
button { font: inherit; }
svg { display: inline-block; vertical-align: middle; }
.lp-wrap { width: min(1160px, calc(100% - 48px)); margin-inline: auto; }
.lp-section { padding-block: var(--section-space); }
.lp-band { background: var(--lavender); }
.lp-band-soft { background: var(--lavender-deep); }
.lp-kicker {
  display: inline-flex; align-items: center; gap: 8px; color: #5b4bb7;
  font-size: .76rem; font-weight: 750; letter-spacing: .12em; text-transform: uppercase;
}
.lp-kicker svg { width: 17px; height: 17px; }
.lp-section h2 { margin: 14px 0 16px; font-size: clamp(2rem, 4vw, 3.35rem); line-height: 1.1; letter-spacing: -.045em; }
.lp-section-intro { max-width: 650px; color: var(--muted); font-size: 1.08rem; }
.lp-button {
  min-height: 48px; display: inline-flex; align-items: center; justify-content: center; gap: 9px;
  padding: 0 19px; border: 1px solid transparent; border-radius: 12px;
  background: var(--blue); color: #fff; font-weight: 700; box-shadow: 0 8px 20px rgba(37, 99, 235, .18);
  transition: transform .2s ease, box-shadow .2s ease, background .2s ease;
}
.lp-button:hover { transform: translateY(-2px); background: #1d4ed8; box-shadow: 0 12px 25px rgba(37, 99, 235, .24); }
.lp-button svg { width: 18px; height: 18px; }
.lp-button-quiet { color: var(--ink); background: #fff; border-color: var(--line); box-shadow: none; }
.lp-button-quiet:hover { color: var(--blue); background: #f8fafc; box-shadow: 0 7px 18px rgba(15, 23, 42, .08); }
.lp-button-light { color: var(--ink); background: #fff; box-shadow: none; }
.lp-button-light:hover { background: #f8fafc; }
.lp-focus:focus-visible, a:focus-visible, button:focus-visible {
  outline: 3px solid #a78bfa; outline-offset: 4px; border-radius: 5px;
}

/* Navigation */
.lp-header {
  position: sticky; z-index: 20; top: 0; border-bottom: 1px solid rgba(226, 232, 240, .74);
  background: rgba(255, 255, 255, .82); backdrop-filter: blur(16px);
  box-shadow: 0 0 0 rgba(15, 23, 42, 0);
  transition: background-color 240ms ease, box-shadow 240ms ease, border-color 240ms ease;
}
.lp-header.is-scrolled { background: rgba(255, 255, 255, .96); border-color: rgba(226, 232, 240, .95); box-shadow: 0 8px 24px rgba(15, 23, 42, .06); }
.lp-nav { height: 76px; display: flex; align-items: center; justify-content: space-between; gap: 22px; }
.lp-brand { display: inline-flex; align-items: center; gap: 10px; flex: 0 0 auto; font-size: 1.06rem; font-weight: 800; letter-spacing: -.035em; }
.lp-brand-mark {
  display: grid; place-items: center; width: 36px; height: 36px; color: var(--blue);
  border: 1px solid #dbeafe; border-radius: 11px; background: linear-gradient(145deg, #eff6ff, #f5f3ff);
}
.lp-brand-mark svg { width: 20px; height: 20px; }
.lp-links { display: flex; align-items: center; gap: clamp(13px, 2vw, 27px); margin: 0; padding: 0; list-style: none; }
.lp-links a, .lp-auth-links a { color: #475569; font-size: .87rem; font-weight: 620; }
.lp-mobile-login { display: none; }
.lp-links a:hover, .lp-auth-links a:hover { color: var(--blue); }
.lp-auth-links { display: flex; align-items: center; gap: 18px; flex: 0 0 auto; }
.lp-auth-links .lp-button { min-height: 42px; padding-inline: 15px; color: #fff; font-size: .85rem; }
.lp-mobile-toggle { display: none; width: 43px; height: 43px; border: 1px solid var(--line); border-radius: 12px; background: #fff; color: var(--ink); }
.lp-mobile-toggle svg { width: 20px; height: 20px; }
.lp-page-progress { position: fixed; z-index: 60; inset: 0 0 auto; height: 3px; pointer-events: none; background: transparent; }
.lp-page-progress span { display: block; width: 100%; height: 100%; background: linear-gradient(90deg, var(--blue), var(--violet)); transform: scaleX(0); transform-origin: left center; will-change: transform; }

/* Hero */
.lp-hero {
  position: relative; isolation: isolate; overflow: hidden;
  padding-block: clamp(70px, 8vw, 112px) clamp(78px, 9vw, 125px);
  background:
    radial-gradient(ellipse at 86% 12%, rgba(231, 220, 255, .68), transparent 36%),
    radial-gradient(ellipse at 71% 88%, rgba(219, 234, 254, .32), transparent 36%),
    #fff;
}
.lp-hero::before {
  content: ""; position: absolute; z-index: 0; top: 7%; right: 0; width: 45%; height: 79%;
  pointer-events: none; opacity: .64;
  background-image: radial-gradient(circle, rgba(124, 58, 237, .25) 1px, transparent 1.45px);
  background-size: 19px 19px;
  mask-image: radial-gradient(ellipse at 85% 18%, #000 0, rgba(0,0,0,.75) 18%, transparent 68%);
}
.lp-hero-grid { position: relative; z-index: 1; display: grid; grid-template-columns: minmax(0, .93fr) minmax(440px, 1.07fr); align-items: center; gap: clamp(42px, 7vw, 92px); }
.lp-hero-copy { position: relative; z-index: 1; }
.lp-badge {
  display: inline-flex; align-items: center; gap: 8px; padding: 7px 12px; border: 1px solid #e4dcff;
  border-radius: 999px; color: #5b43b3; background: #faf8ff; font-size: .78rem; font-weight: 700;
}
.lp-badge svg { width: 16px; height: 16px; }
.lp-hero h1 { max-width: 690px; margin: 23px 0 20px; font-size: clamp(3rem, 5.3vw, 5rem); line-height: .99; letter-spacing: -.065em; }
.lp-hero h1 span { color: var(--violet); }
.lp-hero-copy > p { max-width: 535px; margin: 0; color: var(--muted); font-size: clamp(1.04rem, 1.35vw, 1.18rem); }
.lp-hero-actions { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 30px; }
.lp-compat { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 35px; color: #64748b; font-size: .77rem; }
.lp-compat-label { margin-right: 3px; font-weight: 650; }
.lp-compat-item { display: inline-flex; align-items: center; gap: 6px; padding: 7px 10px; border: 1px solid #e8edf4; border-radius: 999px; background: #fff; color: #334155; font-weight: 650; }
.lp-compat-item svg { width: 14px; height: 14px; color: var(--violet); }
.lp-hero-art { position: relative; isolation: isolate; min-height: 500px; perspective: 1300px; }
.lp-hero-art::before, .lp-hero-art::after { content: ""; position: absolute; z-index: 0; pointer-events: none; }
.lp-hero-art::before {
  width: 78%; aspect-ratio: 1; top: 3%; right: -5%; border-radius: 50%;
  background: radial-gradient(circle at 42% 42%, rgba(219, 211, 255, .74), rgba(237, 232, 255, .36) 48%, transparent 72%);
  animation: lp-aura-drift 20s ease-in-out infinite alternate;
}
.lp-hero-art::after {
  width: 52%; height: 60%; left: 2%; bottom: 0; border-radius: 46% 54% 62% 38% / 43% 43% 57% 57%;
  background: linear-gradient(145deg, rgba(219, 234, 254, .42), rgba(237, 232, 255, .08));
  filter: blur(2px); transform: rotate(-12deg);
}
.lp-orb { position: absolute; border-radius: 50%; filter: blur(2px); pointer-events: none; }
.lp-orb-one { width: 330px; height: 330px; top: 65px; right: 2%; background: radial-gradient(circle, #e7dcff 0, rgba(238, 231, 255, .55) 55%, transparent 72%); }
.lp-orb-two { width: 260px; height: 260px; bottom: 0; left: -7%; background: radial-gradient(circle, #dbeafe 0, rgba(219, 234, 254, .4) 55%, transparent 72%); }
.lp-workspace-preview {
  position: absolute; z-index: 1; top: 35px; left: 3%; width: 95%; min-height: 400px; display: grid; grid-template-columns: 155px 1fr;
  overflow: hidden; border: 1px solid rgba(216, 221, 234, .95); border-radius: 22px; background: rgba(255,255,255,.94);
  box-shadow: var(--shadow);
  transform: translate3d(var(--pointer-x, 0px), calc(var(--pointer-y, 0px) + var(--scroll-drift, 0px)), 0) rotateY(-9deg) rotateX(3deg) rotateZ(-1.5deg);
  transform-style: preserve-3d; transition: transform 420ms cubic-bezier(.2,.72,.24,1), box-shadow 300ms ease;
}
.lp-orb-one { animation: lp-orb-drift 9s ease-in-out infinite alternate; }
.lp-orb-two { animation: lp-orb-drift 11s ease-in-out -3s infinite alternate-reverse; }
.lp-float-upload { animation: lp-float-note 6s ease-in-out infinite; }
.lp-float-citation { animation: lp-float-note 7s ease-in-out -2s infinite; }
.lp-preview-sidebar { padding: 18px 12px; border-right: 1px solid #edf0f5; background: #fbfcff; }
.lp-mini-brand { display: flex; align-items: center; gap: 7px; padding: 3px 3px 18px; color: #1e293b; font-size: .76rem; font-weight: 800; }
.lp-mini-mark { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 7px; color: var(--blue); background: #eff6ff; }
.lp-mini-mark svg { width: 14px; height: 14px; }
.lp-side-label { margin: 8px 5px 6px; color: #94a3b8; font-size: .55rem; font-weight: 750; letter-spacing: .1em; text-transform: uppercase; }
.lp-side-item { display: flex; align-items: center; gap: 7px; padding: 7px 7px; border-radius: 7px; color: #64748b; font-size: .64rem; }
.lp-side-item svg { width: 13px; height: 13px; color: #94a3b8; }
.lp-side-item.active { color: #3546a8; background: #eff2ff; font-weight: 700; }
.lp-side-item.active svg { color: var(--violet); }
.lp-preview-main { min-width: 0; padding: 20px 21px; }
.lp-preview-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; color: #64748b; font-size: .62rem; }
.lp-preview-crumb { display: flex; align-items: center; gap: 6px; }
.lp-preview-avatar { display: grid; place-items: center; width: 25px; height: 25px; border-radius: 50%; color: #5b43b3; background: #f1eaff; font-size: .58rem; font-weight: 800; }
.lp-preview-heading { margin: 23px 0 5px; font-size: 1.04rem; font-weight: 780; letter-spacing: -.03em; }
.lp-preview-sub { color: #94a3b8; font-size: .64rem; }
.lp-subject-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 18px; }
.lp-subject-card { min-height: 106px; padding: 12px; border: 1px solid #e7eaf2; border-radius: 12px; background: linear-gradient(145deg,#fff,#fbfaff); }
.lp-subject-code { display: flex; align-items: center; justify-content: space-between; gap: 6px; color: #475569; font-size: .58rem; font-weight: 750; }
.lp-subject-code span:last-child { color: #16a34a; font-size: .53rem; }
.lp-subject-card strong { display: block; margin-top: 9px; font-size: .72rem; }
.lp-subject-meta { margin-top: 5px; color: #94a3b8; font-size: .56rem; }
.lp-tool-card { margin-top: 13px; padding: 12px; border: 1px solid #ddd6fe; border-radius: 12px; background: linear-gradient(110deg,#faf8ff,#fff); }
.lp-tool-head { display: flex; align-items: center; gap: 7px; color: #4c3a92; font-size: .62rem; font-weight: 760; }
.lp-tool-head svg { width: 14px; height: 14px; }
.lp-tool-query { margin-top: 9px; color: #334155; font-size: .61rem; font-weight: 650; }
.lp-tool-result { display: grid; grid-template-columns: 24px 1fr; gap: 8px; margin-top: 8px; padding: 8px; border: 1px solid #edf0f5; border-radius: 8px; background: #fff; }
.lp-result-page { display: grid; place-items: center; height: 29px; border-radius: 5px; color: #7c3aed; background: #f3efff; font-size: .52rem; font-weight: 750; }
.lp-result-copy { min-width: 0; color: #64748b; font-size: .52rem; line-height: 1.45; }
.lp-result-copy strong { display: block; color: #334155; font-size: .56rem; }
.lp-floating-note { position: absolute; z-index: 2; display: flex; align-items: center; gap: 9px; padding: 10px 13px; border: 1px solid #e7eaf2; border-radius: 13px; background: #fff; box-shadow: 0 12px 28px rgba(15,23,42,.1); color: #475569; font-size: .67rem; font-weight: 700; }
.lp-floating-note svg { width: 17px; height: 17px; color: var(--violet); }
.lp-float-upload { top: 4px; right: 1%; }
.lp-float-citation { bottom: 20px; left: 0; }

/* Problem narrative */
.lp-section[aria-labelledby="problem-title"] {
  position: relative; isolation: isolate;
  background:
    radial-gradient(ellipse at 92% 12%, rgba(232, 226, 255, .52), transparent 34%),
    var(--lavender);
}
.lp-section[aria-labelledby="problem-title"]::before {
  content: ""; position: absolute; z-index: -1; right: 0; bottom: 4%; width: 48%; height: 66%;
  pointer-events: none; opacity: .38; border-radius: 50%;
  background: repeating-radial-gradient(ellipse at 100% 100%, transparent 0 26px, rgba(124, 58, 237, .16) 27px 28px, transparent 29px 54px);
  opacity: .48; mask-image: linear-gradient(140deg, transparent 0, #000 52%, #000 100%);
}
.lp-problem-grid { display: grid; grid-template-columns: .72fr 1.28fr; align-items: start; gap: clamp(48px, 9vw, 130px); }
.lp-sticky-copy { position: sticky; top: 125px; }
.lp-sticky-copy h2 { max-width: 440px; }
.lp-sticky-copy p { max-width: 390px; color: var(--muted); }
.lp-pain-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.lp-pain-card { position: relative; min-height: 175px; padding: 20px; border: 1px solid rgba(219, 213, 245, .9); border-radius: 18px; background: rgba(255,255,255,.84); box-shadow: 0 8px 22px rgba(51, 41, 96, .045); }
.lp-pain-card:nth-child(even) { transform: translateY(22px); }
.lp-pain-num { display: inline-grid; place-items: center; width: 29px; height: 29px; border: 1px solid #e7e2fb; border-radius: 9px; color: #765bc7; background: #faf8ff; font-size: .68rem; font-weight: 800; }
.lp-pain-card h3 { margin: 14px 0 7px; font-size: 1rem; line-height: 1.3; letter-spacing: -.02em; }
.lp-pain-card p { margin: 0; color: #64748b; font-size: .84rem; }
.lp-converge { position: relative; display: flex; align-items: center; gap: 14px; margin-top: 38px; padding: 19px; border: 1px solid #d8d0f6; border-radius: 16px; background: #fff; box-shadow: 0 12px 30px rgba(87, 65, 157, .09); }
.lp-converge::before { content: ""; position: absolute; left: 50%; bottom: 100%; width: 1px; height: 39px; background: linear-gradient(180deg, #c4b5fd, #a78bfa); transform: scaleY(0); transform-origin: bottom; transition: transform 600ms var(--motion-ease); }
.lp-converge.is-visible::before { transform: scaleY(1); }
.lp-converge-icon { display: grid; place-items: center; flex: 0 0 42px; height: 42px; border-radius: 13px; color: #fff; background: linear-gradient(140deg,var(--blue),var(--violet)); }
.lp-converge-icon svg { width: 21px; height: 21px; }
.lp-converge strong { display: block; font-size: .92rem; }
.lp-converge small { display: block; margin-top: 2px; color: #64748b; font-size: .76rem; }

/* Interactive process */
section#how-it-works { position: relative; isolation: isolate; }
.lp-how-head { display: flex; align-items: end; justify-content: space-between; gap: 30px; }
.lp-how-head > div:first-child { max-width: 650px; }
.lp-timeline { position: relative; isolation: isolate; margin-top: 42px; }
.lp-timeline::before {
  content: ""; position: absolute; z-index: -1; inset: -34px -4% -28px;
  pointer-events: none; border-radius: 32px; opacity: .78;
  background:
    radial-gradient(circle at 10% 17%, rgba(124,58,237,.26) 1.4px, transparent 2px),
    radial-gradient(circle at 90% 82%, rgba(37,99,235,.24) 1.4px, transparent 2px),
    linear-gradient(32deg, transparent 48.7%, rgba(124,58,237,.09) 49%, rgba(124,58,237,.09) 49.3%, transparent 49.6%),
    linear-gradient(148deg, transparent 48.8%, rgba(37,99,235,.085) 49.1%, rgba(37,99,235,.085) 49.35%, transparent 49.7%),
    radial-gradient(ellipse at 52% 46%, rgba(237,232,255,.78), transparent 68%);
}
.lp-step-tabs { position: relative; display: grid; grid-template-columns: repeat(3,1fr); gap: 12px; padding-bottom: 25px; }
.lp-step-track { position: absolute; z-index: 0; top: 24px; left: 12%; right: 12%; height: 2px; background: #e8e5f2; }
.lp-step-track::before { content: ""; position: absolute; inset: -3px 0; pointer-events: none; background: radial-gradient(circle at 0 50%, #c4b5fd 0 3px, transparent 3.6px), radial-gradient(circle at 50% 50%, #d8d1ec 0 3px, transparent 3.6px), radial-gradient(circle at 100% 50%, #c4b5fd 0 3px, transparent 3.6px); }
.lp-step-progress { position: relative; width: 0; height: 100%; border-radius: 2px; background: linear-gradient(90deg,var(--blue),var(--violet)); transition: width .35s ease; }
.lp-step-progress::after { content: ""; position: absolute; top: 50%; left: 100%; width: 7px; height: 7px; border: 1px solid #fff; border-radius: 50%; background: var(--violet); box-shadow: 0 0 0 3px rgba(124,58,237,.12); transform: translate(-50%, -50%); }
.lp-step-tab { position: relative; z-index: 1; display: flex; align-items: center; gap: 11px; padding: 5px 0; border: 0; background: transparent; color: #64748b; text-align: left; cursor: pointer; }
.lp-step-tab-number { display: grid; place-items: center; flex: 0 0 40px; height: 40px; border: 1px solid #dfe4ec; border-radius: 50%; background: #fff; color: #64748b; font-size: .75rem; font-weight: 800; transition: color .2s ease, border-color .2s ease, background .2s ease; }
.lp-step-tab.active { color: var(--ink); }
.lp-step-tab.active .lp-step-tab-number { border-color: var(--violet); color: #fff; background: linear-gradient(140deg,var(--blue),var(--violet)); box-shadow: 0 5px 13px rgba(124,58,237,.2); }
.lp-step-tab-label { font-size: .9rem; font-weight: 750; }
.lp-step-tab small { display: block; color: #94a3b8; font-size: .72rem; font-weight: 500; }
.lp-stage { min-height: 360px; overflow: hidden; border: 1px solid #e6e8ef; border-radius: 22px; background: #fff; box-shadow: 0 20px 55px rgba(15,23,42,.065); }
.lp-stage-panel { display: grid; grid-template-columns: .8fr 1.2fr; width: 100%; min-height: 360px; }
.lp-stage-panel:not(:last-child) { border-bottom: 1px solid var(--line); }
.lp-js-enabled .lp-stage { display: grid; position: relative; }
.lp-js-enabled .lp-stage-panel { grid-area: 1 / 1; border-bottom: 0; opacity: 0; visibility: hidden; pointer-events: none; transform: translateY(12px); transition: opacity 380ms ease, transform 420ms var(--motion-ease), visibility 380ms; }
.lp-js-enabled .lp-stage-panel[hidden] { display: grid; }
.lp-js-enabled .lp-stage-panel.is-active { opacity: 1; visibility: visible; pointer-events: auto; transform: translateY(0); }
.lp-stage-copy { padding: clamp(24px,4vw,45px); background: linear-gradient(155deg,#faf9ff,#fff 70%); }
.lp-stage-step { color: #765bc7; font-size: .72rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
.lp-stage-copy h3 { margin: 12px 0; font-size: clamp(1.5rem,2.6vw,2rem); line-height: 1.15; letter-spacing: -.04em; }
.lp-stage-copy p { color: var(--muted); font-size: .95rem; }
.lp-stage-list { display: grid; gap: 10px; margin: 22px 0 0; padding: 0; list-style: none; }
.lp-stage-list li { display: flex; gap: 8px; color: #475569; font-size: .83rem; }
.lp-stage-list svg { flex: 0 0 16px; margin-top: 3px; color: #16a34a; }
.lp-stage-visual { display: grid; place-items: center; padding: 26px; background: radial-gradient(ellipse at 50% 45%,#f1eeff 0,#fafaff 45%,#fff 76%); }
.lp-demo-window { width: min(100%,440px); overflow: hidden; border: 1px solid #e1e5ee; border-radius: 16px; background: #fff; box-shadow: 0 16px 38px rgba(45,35,90,.12); }
.lp-demo-bar { display: flex; align-items: center; gap: 5px; height: 34px; padding: 0 12px; border-bottom: 1px solid #eef0f5; background: #fcfcfe; }
.lp-demo-dot { width: 7px; height: 7px; border-radius: 50%; background: #e2e8f0; }
.lp-demo-title { margin-left: 7px; color: #94a3b8; font-size: .62rem; }
.lp-upload-demo { padding: 20px; }
.lp-dropzone { display: grid; justify-items: center; padding: 19px 12px; border: 1px dashed #c4b5fd; border-radius: 12px; background: #fbfaff; text-align: center; }
.lp-drop-icon { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; color: var(--violet); background: #f0eaff; }
.lp-dropzone strong { margin-top: 8px; font-size: .75rem; }
.lp-dropzone small { margin-top: 2px; color: #94a3b8; font-size: .62rem; }
.lp-file-row { display: grid; grid-template-columns: 29px 1fr auto; align-items: center; gap: 9px; margin-top: 9px; padding: 9px; border: 1px solid #edf0f4; border-radius: 9px; }
.lp-file-type { display: grid; place-items: center; height: 29px; border-radius: 7px; color: #b91c1c; background: #fff1f2; font-size: .54rem; font-weight: 850; }
.lp-file-type.ppt { color: #c2410c; background: #fff7ed; }
.lp-file-type.doc { color: #1d4ed8; background: #eff6ff; }
.lp-file-row strong { display: block; font-size: .65rem; }
.lp-file-row small { color: #94a3b8; font-size: .56rem; }
.lp-file-status { color: #16a34a; font-size: .57rem; font-weight: 700; }
.lp-tree-demo { width: min(100%,390px); padding: 19px; border: 1px solid #e1e5ee; border-radius: 15px; background: #fff; box-shadow: 0 14px 30px rgba(45,35,90,.1); }
.lp-tree-title { margin-bottom: 12px; color: #94a3b8; font-size: .62rem; font-weight: 750; letter-spacing: .08em; text-transform: uppercase; }
.lp-tree-row { display: flex; align-items: center; gap: 9px; margin-top: 7px; padding: 9px 10px; border: 1px solid #edf0f5; border-radius: 9px; color: #475569; font-size: .68rem; }
.lp-tree-row svg { width: 15px; height: 15px; color: var(--violet); }
.lp-tree-row.indent { margin-left: 19px; background: #fcfbff; }
.lp-tree-row.deep { margin-left: 39px; background: #f8faff; }
.lp-tree-tag { margin-left: auto; color: #94a3b8; font-size: .55rem; }
.lp-connect-demo { width: min(100%,400px); padding: 20px; border: 1px solid #e1e5ee; border-radius: 15px; background: #fff; box-shadow: 0 14px 30px rgba(45,35,90,.1); }
.lp-connect-url { padding: 10px 12px; border: 1px solid #e8eaf0; border-radius: 9px; color: #475569; background: #fafbfc; font: .65rem ui-monospace,monospace; }
.lp-connect-apps { display: flex; gap: 8px; margin-top: 14px; }
.lp-connect-app { flex: 1; padding: 10px; border: 1px solid #e8eaf0; border-radius: 10px; color: #334155; font-size: .65rem; font-weight: 750; text-align: center; }
.lp-connected { margin-top: 14px; padding: 12px; border: 1px solid #d6f0df; border-radius: 10px; color: #166534; background: #f4fcf6; font-size: .65rem; }
.lp-connected strong { display: block; margin-bottom: 5px; }
.lp-connected span { color: #475569; }

/* Capabilities and audience */
.lp-section[aria-labelledby="capabilities-title"] { background: radial-gradient(ellipse at 86% 44%, rgba(229,221,255,.6), transparent 43%), var(--lavender); }
.lp-cap-layout { position: relative; isolation: isolate; display: grid; grid-template-columns: .8fr 1.2fr; gap: clamp(38px,8vw,110px); align-items: start; }
.lp-cap-layout::before {
  content: ""; position: absolute; z-index: -1; top: 5%; right: -4%; width: 43%; height: 88%;
  pointer-events: none; opacity: .36; border-radius: 28px;
  background-image: linear-gradient(rgba(124,58,237,.16) 1px, transparent 1px), linear-gradient(90deg, rgba(124,58,237,.16) 1px, transparent 1px);
  background-size: 28px 28px; mask-image: radial-gradient(ellipse at 70% 40%, #000, transparent 73%);
}
.lp-cap-lead { position: sticky; top: 125px; }
.lp-cap-lead p { max-width: 390px; color: var(--muted); }
.lp-cap-grid { display: grid; grid-template-columns: repeat(6,1fr); gap: 13px; }
.lp-cap-card { grid-column: span 3; min-height: 197px; padding: 21px; border: 1px solid #ded9f1; border-radius: 18px; background: rgba(255,255,255,.88); }
.lp-cap-card:nth-child(1), .lp-cap-card:nth-child(2) { grid-column: span 3; }
.lp-cap-card:nth-child(n+3) { grid-column: span 2; }
.lp-cap-icon { display: grid; place-items: center; width: 39px; height: 39px; border: 1px solid #e8e1ff; border-radius: 12px; color: #6d4cc3; background: #faf8ff; }
.lp-cap-icon svg { width: 19px; height: 19px; }
.lp-cap-card h3 { margin: 14px 0 7px; font-size: .99rem; letter-spacing: -.025em; }
.lp-cap-card p { margin: 0; color: #64748b; font-size: .82rem; line-height: 1.55; }
.lp-cap-card { transition: transform 240ms ease, box-shadow 240ms ease, border-color 240ms ease; }
.lp-cap-card:hover { transform: translateY(-4px); border-color: #cfc5f3; box-shadow: 0 14px 30px rgba(57, 44, 112, .08); }
.lp-cap-icon { transition: transform 240ms var(--motion-ease), background-color 240ms ease, color 240ms ease; }
.lp-cap-card:hover .lp-cap-icon { transform: translateY(-2px) rotate(-4deg); color: #5b43b3; background: #f1ecff; }
.lp-audience-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 36px; }
.lp-audience-card { display: flex; flex-direction: column; padding: clamp(23px,4vw,38px); border: 1px solid var(--line); border-radius: 21px; background: #fff; box-shadow: 0 12px 32px rgba(15,23,42,.04); }
.lp-audience-card.university { border-color: #ded8f4; background: linear-gradient(150deg,#fff,#fbfaff); }
.lp-audience-card { transition: transform 280ms var(--motion-ease), box-shadow 280ms ease, border-color 280ms ease; }
.lp-audience-card:hover { transform: translateY(-4px); border-color: #cfc5f3; box-shadow: 0 18px 38px rgba(37, 30, 78, .09); }
.lp-audience-card h3 { margin: 18px 0 8px; font-size: 1.35rem; letter-spacing: -.035em; }
.lp-audience-card > p { min-height: 55px; margin: 0; color: var(--muted); font-size: .92rem; }
.lp-audience-list { display: grid; gap: 10px; margin: 23px 0 28px; padding: 0; list-style: none; }
.lp-audience-list li { display: flex; align-items: flex-start; gap: 9px; color: #475569; font-size: .86rem; }
.lp-audience-list svg { flex: 0 0 17px; margin-top: 3px; color: #16a34a; }
.lp-audience-card .lp-button { align-self: flex-start; margin-top: auto; }

/* About, contribute, CTA, footer */
.lp-about-grid { display: grid; grid-template-columns: 1fr 1fr; align-items: center; gap: clamp(45px,9vw,120px); }
.lp-about-illustration { position: relative; isolation: isolate; min-height: 360px; display: grid; place-items: center; }
.lp-about-illustration::before, .lp-about-illustration::after { content: ""; position: absolute; z-index: -1; pointer-events: none; }
.lp-about-illustration::before { width: 68%; height: 66%; top: 12%; left: 12%; border-radius: 57% 43% 39% 61% / 48% 35% 65% 52%; background: linear-gradient(145deg, rgba(221,213,255,.68), rgba(233,240,255,.46)); transform: translateY(var(--about-parallax, 0px)) rotate(-12deg); }
.lp-about-illustration::after { width: 34%; height: 36%; right: 7%; bottom: 10%; border-radius: 50%; background: radial-gradient(circle, rgba(210,199,255,.63), rgba(210,199,255,0)); filter: blur(2px); }
.lp-about-glow { position: absolute; width: min(90%,370px); aspect-ratio: 1; border-radius: 50%; background: radial-gradient(circle,#e4dcff 0,#f1edff 53%,rgba(246,244,255,0) 72%); transform: translateY(calc(var(--about-parallax, 0px) * -.55)); }
.lp-paper { position: absolute; width: 190px; height: 248px; padding: 19px; border: 1px solid #e3e6ee; border-radius: 14px; background: #fff; box-shadow: 0 22px 45px rgba(50,39,100,.12); }
.lp-paper.back { transform: translate(-76px,13px) rotate(-12deg); background: #fdfcff; }
.lp-paper.front { transform: translate(43px,-5px) rotate(8deg); }
.lp-paper.back { animation: lp-paper-drift-back 8s ease-in-out infinite; }
.lp-paper.front { animation: lp-paper-drift-front 7s ease-in-out -1.5s infinite; }
.lp-paper-top { display: flex; align-items: center; gap: 7px; padding-bottom: 14px; border-bottom: 1px solid #edf0f4; color: #4f46a5; font-size: .61rem; font-weight: 750; }
.lp-paper-top svg { width: 15px; height: 15px; }
.lp-paper-title { margin-top: 15px; color: #334155; font-size: .75rem; font-weight: 750; }
.lp-paper-line { height: 5px; margin-top: 9px; border-radius: 5px; background: #edf0f5; }
.lp-paper-line.short { width: 66%; }
.lp-paper-highlight { height: 29px; margin-top: 12px; border-radius: 7px; background: #f0ebff; }
.lp-orbit-tag { position: absolute; z-index: 2; display: flex; align-items: center; gap: 8px; padding: 9px 12px; border: 1px solid #e5e7eb; border-radius: 12px; background: #fff; box-shadow: 0 10px 25px rgba(15,23,42,.08); color: #475569; font-size: .66rem; font-weight: 730; }
.lp-orbit-tag svg { width: 16px; height: 16px; color: var(--violet); }
.lp-orbit-tag.top { top: 27px; right: 3%; }
.lp-orbit-tag.bottom { bottom: 30px; left: 0; }
.lp-about-copy p { color: var(--muted); font-size: 1.01rem; }
.lp-about-copy .lp-about-mission { color: var(--ink); font-size: 1.13rem; font-weight: 570; }
.lp-split-grid { display: grid; grid-template-columns: 1.08fr .92fr; gap: 18px; }
.lp-open-card, .lp-contact-card { padding: clamp(25px,4vw,42px); border: 1px solid var(--line); border-radius: 22px; background: #fff; }
.lp-open-card { background: linear-gradient(150deg,#fff,#fbfaff); }
.lp-open-card h2, .lp-contact-card h2 { margin: 14px 0 12px; font-size: clamp(1.7rem,3vw,2.4rem); }
.lp-open-card p, .lp-contact-card p { color: var(--muted); }
.lp-action-links { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 24px; }
.lp-action-link { display: inline-flex; align-items: center; gap: 7px; min-height: 42px; padding: 0 12px; border: 1px solid #e4e7ee; border-radius: 10px; color: #334155; background: #fff; font-size: .77rem; font-weight: 680; }
.lp-action-link:hover { border-color: #c4b5fd; color: #5b43b3; }
.lp-action-link svg { width: 16px; height: 16px; }
.lp-contact-links { display: grid; gap: 10px; margin-top: 20px; }
.lp-contact-links a { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 13px 14px; border: 1px solid #e9ecf2; border-radius: 11px; color: #334155; font-size: .83rem; font-weight: 680; }
.lp-contact-links a:hover { border-color: #c4b5fd; background: #fcfbff; }
.lp-contact-links a svg { width: 17px; height: 17px; color: #765bc7; }
.lp-final-cta { padding-block: 22px var(--section-space); }
.lp-final-cta { position: relative; isolation: isolate; overflow: hidden; background: linear-gradient(180deg, #fff 0%, #faf9ff 22%, #f3efff 100%); }
.lp-final-cta::before, .lp-final-cta::after { content: ""; position: absolute; z-index: -1; pointer-events: none; border-radius: 50%; }
.lp-final-cta::before { width: 440px; height: 440px; top: -270px; right: -80px; border: 1px solid rgba(124,58,237,.11); box-shadow: 0 0 0 28px rgba(124,58,237,.025), 0 0 0 62px rgba(124,58,237,.018); background: radial-gradient(circle, rgba(232,225,255,.25), transparent 68%); animation: lp-cta-orbit 24s ease-in-out infinite alternate; }
.lp-final-cta::after { width: 340px; height: 340px; bottom: -240px; left: -100px; background: radial-gradient(circle, rgba(219,234,254,.52), rgba(237,232,255,.2) 55%, transparent 72%); }
.lp-final-cta > .lp-wrap { position: relative; z-index: 1; }
.lp-cta-box { position: relative; overflow: hidden; display: flex; align-items: center; justify-content: space-between; gap: 28px; padding: clamp(30px,5vw,58px); border: 1px solid #e0d9f8; border-radius: 25px; background: linear-gradient(115deg,rgba(246,244,255,.94),rgba(240,235,255,.91) 55%,rgba(247,245,255,.95)); }
.lp-cta-box::after { content: ""; position: absolute; width: 280px; height: 280px; top: -170px; right: 20%; border: 1px solid rgba(124,58,237,.12); border-radius: 50%; box-shadow: 0 0 0 30px rgba(124,58,237,.035), 0 0 0 60px rgba(124,58,237,.025); }
.lp-cta-box::after { animation: lp-cta-drift 10s ease-in-out infinite alternate; }
.lp-cta-copy { position: relative; z-index: 1; }
.lp-cta-copy h2 { margin: 0 0 9px; font-size: clamp(1.8rem,3.5vw,2.8rem); letter-spacing: -.045em; }
.lp-cta-copy p { margin: 0; color: var(--muted); }
.lp-cta-box .lp-button { position: relative; z-index: 1; flex: 0 0 auto; }
.lp-footer { padding: 52px 0 26px; border-top: 1px solid #edf0f5; background: #fff; }
.lp-footer-top { display: grid; grid-template-columns: 1.45fr repeat(4,1fr); gap: 34px; padding-bottom: 42px; }
.lp-footer-brand p { max-width: 240px; color: #64748b; font-size: .84rem; }
.lp-footer-col h3 { margin: 5px 0 13px; color: #0f172a; font-size: .78rem; }
.lp-footer-col ul { display: grid; gap: 9px; margin: 0; padding: 0; list-style: none; }
.lp-footer-col a { color: #64748b; font-size: .78rem; }
.lp-footer-col a:hover { color: var(--blue); }
.lp-footer-bottom { display: flex; justify-content: space-between; gap: 18px; padding-top: 20px; border-top: 1px solid #edf0f5; color: #94a3b8; font-size: .72rem; }
.lp-footer-bottom a { color: #64748b; }

@media (max-width: 1060px) {
  .lp-links { gap: 13px; }
  .lp-links a { font-size: .8rem; }
  .lp-auth-links { gap: 12px; }
  .lp-hero-grid { grid-template-columns: minmax(0,.9fr) minmax(400px,1.1fr); gap: 32px; }
  .lp-hero-art { min-height: 455px; }
  .lp-workspace-preview { grid-template-columns: 133px 1fr; min-height: 380px; }
  .lp-preview-main { padding: 17px 15px; }
}
@media (max-width: 860px) {
  .lp-wrap { width: min(100% - 40px, 700px); }
  .lp-nav { height: 68px; }
  .lp-mobile-toggle { display: grid; place-items: center; margin-left: auto; }
  .lp-links {
    position: absolute; top: 67px; left: 0; right: 0; display: none; align-items: stretch; gap: 0;
    padding: 9px 20px 15px; border-bottom: 1px solid var(--line); background: rgba(255,255,255,.98); box-shadow: 0 16px 22px rgba(15,23,42,.07);
  }
  .lp-links.open { display: flex; flex-direction: column; }
  .lp-links a { display: block; padding: 10px 0; font-size: .91rem; }
  .lp-auth-links { margin-left: 0; }
  .lp-auth-links .lp-mobile-hide { display: none; }
  .lp-links .lp-mobile-login { display: block; }
  .lp-auth-links .lp-button { min-height: 40px; }
  .lp-hero-grid { grid-template-columns: 1fr; gap: 22px; }
  .lp-hero-copy { max-width: 660px; }
  .lp-hero h1 { max-width: 650px; font-size: clamp(3rem,9vw,5rem); }
  .lp-hero-art { width: min(100%,620px); margin: 0 auto; }
  .lp-problem-grid, .lp-cap-layout { grid-template-columns: 1fr; gap: 34px; }
  .lp-sticky-copy, .lp-cap-lead { position: static; }
  .lp-sticky-copy h2 { max-width: 570px; }
  .lp-cap-lead p { max-width: 650px; }
  .lp-how-head { display: block; }
  .lp-stage { grid-template-columns: 1fr 1.05fr; }
  .lp-about-grid { gap: 35px; }
  .lp-footer-top { grid-template-columns: 1.3fr repeat(2,1fr); }
}
@media (max-width: 600px) {
  .lp-wrap { width: calc(100% - 36px); }
  .lp-section { padding-block: 76px; }
  .lp-hero { padding-block: 57px 72px; }
  .lp-hero h1 { font-size: clamp(2.72rem,13vw,4.2rem); }
  .lp-hero-actions { align-items: stretch; flex-direction: column; }
  .lp-hero-actions .lp-button { width: 100%; }
  .lp-compat { align-items: flex-start; gap: 7px; }
  .lp-compat-label { flex-basis: 100%; }
  .lp-hero-art { min-height: 385px; margin-top: 5px; }
  .lp-workspace-preview { top: 31px; left: 0; width: 100%; min-height: 330px; grid-template-columns: 92px 1fr; border-radius: 16px; transform: rotateY(-4deg) rotateZ(-1deg); }
  .lp-preview-sidebar { padding: 12px 7px; }
  .lp-mini-brand { gap: 4px; font-size: .62rem; }
  .lp-mini-mark { width: 20px; height: 20px; }
  .lp-side-item { gap: 4px; padding: 7px 4px; font-size: .55rem; }
  .lp-side-item svg { width: 11px; height: 11px; }
  .lp-preview-main { padding: 12px 9px; }
  .lp-preview-top { font-size: .52rem; }
  .lp-preview-heading { margin-top: 15px; font-size: .86rem; }
  .lp-preview-sub { font-size: .55rem; }
  .lp-subject-grid { gap: 6px; margin-top: 12px; }
  .lp-subject-card { min-height: 83px; padding: 8px; }
  .lp-subject-code { font-size: .5rem; }
  .lp-subject-code span:last-child { font-size: .45rem; }
  .lp-subject-card strong { margin-top: 6px; font-size: .61rem; }
  .lp-subject-meta { font-size: .48rem; }
  .lp-tool-card { margin-top: 9px; padding: 8px; }
  .lp-tool-head, .lp-tool-query { font-size: .53rem; }
  .lp-tool-result { grid-template-columns: 21px 1fr; gap: 6px; margin-top: 6px; padding: 6px; }
  .lp-result-page { height: 25px; font-size: .45rem; }
  .lp-result-copy, .lp-result-copy strong { font-size: .46rem; }
  .lp-floating-note { padding: 8px 9px; font-size: .57rem; }
  .lp-floating-note svg { width: 14px; height: 14px; }
  .lp-float-upload { top: 0; right: 0; }
  .lp-float-citation { bottom: 0; left: 0; }
  .lp-pain-grid { grid-template-columns: 1fr; gap: 10px; }
  .lp-pain-card { min-height: 0; padding: 17px; }
  .lp-pain-card:nth-child(even) { transform: none; }
  .lp-converge { align-items: flex-start; margin-top: 20px; padding: 15px; }
  .lp-step-tabs { gap: 4px; padding-bottom: 15px; }
  .lp-step-track { top: 19px; left: 13%; right: 13%; }
  .lp-step-tab { flex-direction: column; align-items: center; gap: 6px; text-align: center; }
  .lp-step-tab-number { flex-basis: 38px; width: 38px; height: 38px; }
  .lp-step-tab-label { font-size: .76rem; }
  .lp-step-tab small { display: none; }
  .lp-stage { grid-template-columns: 1fr; }
  .lp-stage-panel { grid-template-columns: 1fr; }
  .lp-stage-copy { padding: 24px; }
  .lp-stage-visual { min-height: 275px; padding: 18px; }
  .lp-cap-grid { grid-template-columns: 1fr; }
  .lp-cap-card, .lp-cap-card:nth-child(n) { grid-column: auto; min-height: 0; }
  .lp-audience-grid { grid-template-columns: 1fr; gap: 12px; }
  .lp-audience-card > p { min-height: 0; }
  .lp-about-grid { grid-template-columns: 1fr; }
  .lp-about-illustration { min-height: 315px; }
  .lp-paper { width: 163px; height: 220px; }
  .lp-split-grid { grid-template-columns: 1fr; }
  .lp-cta-box { align-items: flex-start; flex-direction: column; }
  .lp-footer-top { grid-template-columns: 1fr 1fr; gap: 27px 20px; }
  .lp-footer-brand { grid-column: 1 / -1; }
  .lp-footer-bottom { flex-direction: column; }
}
@keyframes lp-orb-drift {
  from { translate: 0 0; }
  to { translate: 0 -12px; }
}
@keyframes lp-aura-drift {
  from { transform: translate3d(-4px, 4px, 0) scale(.98); }
  to { transform: translate3d(7px, -9px, 0) scale(1.025); }
}
@keyframes lp-float-note {
  0%, 100% { translate: 0 0; }
  50% { translate: 0 -7px; }
}
@keyframes lp-paper-drift-back {
  0%, 100% { translate: 0 0; }
  50% { translate: -2px -7px; }
}
@keyframes lp-paper-drift-front {
  0%, 100% { translate: 0 0; }
  50% { translate: 2px 7px; }
}
@keyframes lp-cta-drift {
  from { translate: 0 0; }
  to { translate: -22px 16px; }
}
@keyframes lp-cta-orbit {
  from { transform: translate3d(0, 0, 0) rotate(-4deg); }
  to { transform: translate3d(-12px, 8px, 0) rotate(4deg); }
}
/* Motion is progressive enhancement: without JavaScript, every section stays visible. */
.lp-motion-ready [data-reveal] {
  opacity: 0;
  translate: 0 var(--motion-distance);
  transition: opacity var(--motion-duration) var(--motion-ease) var(--reveal-delay),
    translate var(--motion-duration) var(--motion-ease) var(--reveal-delay);
  will-change: opacity, translate;
}
.lp-motion-ready [data-reveal="from-right"] { translate: 28px 0; }
.lp-motion-ready [data-reveal="from-left"] { translate: -28px 0; }
.lp-motion-ready [data-reveal].is-visible { opacity: 1; translate: none; }
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto !important; }
  *, *::before, *::after {
    scroll-behavior: auto !important;
    transition-duration: .01ms !important;
    animation: none !important;
    scroll-timeline: none !important;
  }
  .lp-button:hover, .lp-workspace-preview, .lp-pain-card:nth-child(even),
  .lp-cap-card:hover, .lp-audience-card:hover { transform: none !important; translate: none !important; }
  .lp-motion-ready [data-reveal] { opacity: 1 !important; translate: none !important; }
}
"""
