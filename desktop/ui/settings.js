const { invoke } = window.__TAURI__.core;

const alertEl = document.getElementById('settings-alert');
const ramBadge = document.getElementById('settings-ram-badge');
const toggleDeep = document.getElementById('toggle-deep');
const toggleRender = document.getElementById('toggle-render');
const toggleReranker = document.getElementById('toggle-reranker');
const pillDeep = document.getElementById('pill-deep');
const pillRender = document.getElementById('pill-render');
const pillReranker = document.getElementById('pill-reranker');
const selectWorkers = document.getElementById('select-workers');
const workersHint = document.getElementById('workers-hint');
const dataDirText = document.getElementById('data-dir-text');
const btnReclaim = document.getElementById('btn-reclaim');
const restartBanner = document.getElementById('restart-banner');
const btnRestartNow = document.getElementById('btn-restart-now');

function fmtRam(gb) {
  const num = Number(gb);
  if (!Number.isFinite(num) || num <= 0) return '';
  return `${num.toFixed(2)} GB`;
}

function setAlert(kind, msg) {
  alertEl.replaceChildren();
  if (!msg) return;
  const d = document.createElement('div');
  d.className = `alert alert-${kind}`;
  d.textContent = msg;
  alertEl.appendChild(d);
}

function setBusy(busy) {
  toggleDeep.disabled = busy;
  toggleRender.disabled = busy;
  toggleReranker.disabled = busy;
  selectWorkers.disabled = busy;
  btnReclaim.disabled = busy;
  btnRestartNow.disabled = busy;
}

function showRestartBanner() {
  restartBanner.style.display = 'flex';
}

function updatePill(el, enabled, downloaded) {
  if (enabled) {
    el.className = 'pill pill-ok';
    el.textContent = 'On';
  } else if (downloaded) {
    el.className = 'pill pill-warn';
    el.textContent = 'Downloaded';
  } else {
    el.className = 'pill pill-off';
    el.textContent = 'Off';
  }
}

function applySettings(s) {
  const ram = fmtRam(s.docker_ram_gb);
  ramBadge.textContent = s.docker_running && ram ? ram : s.docker_running ? 'Running' : 'Stopped';

  toggleDeep.checked = Boolean(s.deep_extraction);
  toggleRender.checked = Boolean(s.slide_rendering);
  toggleReranker.checked = Boolean(s.reranker_enabled);
  selectWorkers.value = s.workers_mode || 'auto';

  updatePill(pillDeep, s.deep_extraction, s.deep_image_pulled);
  updatePill(pillRender, s.slide_rendering, s.libreoffice_image_pulled);
  updatePill(pillReranker, s.reranker_enabled, false);

  workersHint.textContent =
    s.effective_workers === 2
      ? 'Processing up to 2 files at once.'
      : 'Processing 1 file at a time (light on memory).';
  dataDirText.textContent = s.data_dir;
}

async function loadSettings() {
  try {
    const s = await invoke('get_settings');
    applySettings(s);
  } catch (e) {
    setAlert('err', String(e));
  }
}

async function handleToggle(command, enabled, label) {
  setBusy(true);
  setAlert('warn', enabled ? `Turning on ${label}...` : `Turning off ${label}...`);
  try {
    const s = await invoke(command, { enabled });
    applySettings(s);
    setAlert('', '');
    showRestartBanner();
  } catch (e) {
    setAlert('err', String(e));
    await loadSettings();
  } finally {
    setBusy(false);
  }
}

toggleDeep.addEventListener('change', (e) => {
  handleToggle('toggle_deep_extraction', e.target.checked, 'Deep Extraction');
});
toggleRender.addEventListener('change', (e) => {
  handleToggle('toggle_slide_rendering', e.target.checked, 'Slide & Document Images');
});
toggleReranker.addEventListener('change', (e) => {
  handleToggle('toggle_reranker', e.target.checked, 'Smarter Search');
});

selectWorkers.addEventListener('change', async (e) => {
  setBusy(true);
  setAlert('warn', 'Saving processing speed...');
  try {
    const s = await invoke('update_workers_mode', { mode: e.target.value });
    applySettings(s);
    setAlert('', '');
    showRestartBanner();
  } catch (err) {
    setAlert('err', String(err));
    await loadSettings();
  } finally {
    setBusy(false);
  }
});

btnRestartNow.addEventListener('click', async () => {
  setBusy(true);
  setAlert('warn', 'Restarting AcadMess to apply your changes...');
  try {
    await invoke('restart_services');
    restartBanner.style.display = 'none';
    setAlert('ok', 'All set! Your changes are now active.');
    await invoke('open_web_app');
  } catch (err) {
    setAlert('err', String(err));
  } finally {
    setBusy(false);
  }
});

document.getElementById('btn-open-folder').addEventListener('click', () => {
  invoke('open_app_data_folder').catch((e) => setAlert('err', String(e)));
});

btnReclaim.addEventListener('click', async () => {
  setBusy(true);
  setAlert('warn', 'Clearing unused files...');
  try {
    const msg = await invoke('reclaim_space');
    setAlert('ok', msg);
    await loadSettings();
  } catch (e) {
    setAlert('err', String(e));
  } finally {
    setBusy(false);
  }
});

document.getElementById('btn-open-ctrl').addEventListener('click', () => {
  invoke('open_control_window').catch(() => {});
});

loadSettings();
