const { invoke } = window.__TAURI__.core;
const { openUrl } = window.__TAURI__.opener;

const splashRoot = document.getElementById('splash-root');
const logoStage = document.getElementById('logo-stage');
const alertBox = document.getElementById('alert-box');
const heading = document.getElementById('boot-heading');
const sub = document.getElementById('boot-sub');
const progressBar = document.getElementById('progress-bar');
const svcList = document.getElementById('svc-list');
const btnPrimary = document.getElementById('btn-primary-action');
const btnRetry = document.getElementById('btn-retry');
const btnOpenWeb = document.getElementById('btn-open-web');
const btnToggleDetails = document.getElementById('btn-toggle-details');
const detailsPanel = document.getElementById('details-panel');
const metaLine = document.getElementById('meta-line');

let bootStarted = false;
let navigated = false;

document.getElementById('btn-open-settings').addEventListener('click', () => {
  invoke('open_settings_window').catch(() => {});
});
document.getElementById('btn-open-ctrl').addEventListener('click', () => {
  invoke('open_control_window').catch(() => {});
});
btnOpenWeb.addEventListener('click', () => {
  invoke('open_web_app').catch(() => {});
});
btnRetry.addEventListener('click', () => {
  bootStarted = false;
  tick();
});
btnToggleDetails.addEventListener('click', () => {
  const open = detailsPanel.hidden;
  detailsPanel.hidden = !open;
  btnToggleDetails.innerHTML = open
    ? 'Hide container details &#9652;'
    : 'Show container details &#9662;';
});

function setStep(id, mode, stateLabel) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove('is-active', 'is-done', 'is-error');
  if (mode) el.classList.add(mode);
  const lbl = el.querySelector('.step-state');
  if (lbl) lbl.textContent = stateLabel;
}

function showAlert(kind, msg) {
  alertBox.replaceChildren();
  if (!msg) return;
  const div = document.createElement('div');
  div.className = `notice-card ${kind}`;
  div.textContent = msg;
  alertBox.appendChild(div);
}

function renderServices(services, isBooting) {
  svcList.replaceChildren();
  if (!services || !services.length) {
    btnToggleDetails.hidden = true;
    detailsPanel.hidden = true;
    return;
  }
  btnToggleDetails.hidden = false;
  for (const s of services) {
    const row = document.createElement('div');
    row.className = 'svc-row';
    const name = document.createElement('span');
    name.textContent = s.name;
    const pill = document.createElement('span');

    const isOk = s.status === 'running' && (s.health === 'healthy' || s.health === 'none');
    const isStarting = s.status === 'running' && s.health === 'starting';
    const isWaitingDuringBoot =
      isBooting &&
      s.status !== 'running' &&
      (s.container === 'acadmess-local-worker' || s.container === 'acadmess-local-mcp-gateway');

    if (isOk) {
      pill.className = 'pill pill-ok';
      pill.textContent = 'Ready';
    } else if (isStarting) {
      pill.className = 'pill pill-warn';
      pill.textContent = 'Starting';
    } else if (isWaitingDuringBoot) {
      pill.className = 'pill pill-idle';
      pill.textContent = 'Waiting';
    } else {
      pill.className = 'pill pill-err';
      pill.textContent = s.health !== 'none' ? `${s.status} (${s.health})` : s.status;
    }
    row.append(name, pill);
    svcList.appendChild(row);
  }
}

function findService(services, container) {
  return (services || []).find((s) => s.container === container);
}

async function tick() {
  try {
    const st = await invoke('get_status');
    metaLine.textContent = st.docker_running
      ? `Docker ${st.docker_ram_gb} GB RAM · ${st.ingestion_workers} worker${st.ingestion_workers > 1 ? 's' : ''}`
      : 'Waiting for Docker Desktop…';
    metaLine.title = st.data_dir || '';

    const pg = findService(st.services, 'acadmess-local-postgres');
    const app = findService(st.services, 'acadmess-local-app');
    const worker = findService(st.services, 'acadmess-local-worker');
    const gw = findService(st.services, 'acadmess-local-mcp-gateway');
    const isBooting = !st.app_ready && !st.schema_mismatch;

    renderServices(st.services, isBooting);

    if (!st.docker_installed) {
      setStep('step-docker', 'is-error', 'Not found');
      setStep('step-db', '', 'Waiting');
      setStep('step-app', '', 'Waiting');
      setStep('step-mcp', '', 'Waiting');
      progressBar.style.width = '10%';
      heading.textContent = 'Docker Desktop is required';
      sub.textContent = 'Install Docker Desktop, open it once, and click Retry.';
      btnPrimary.style.display = 'inline-flex';
      btnPrimary.textContent = 'Download Docker Desktop';
      btnPrimary.onclick = () => openUrl('https://www.docker.com/products/docker-desktop/');
      btnRetry.style.display = 'inline-flex';
      return;
    }

    if (!st.docker_running) {
      setStep('step-docker', 'is-active', 'Starting');
      setStep('step-db', '', 'Waiting');
      setStep('step-app', '', 'Waiting');
      setStep('step-mcp', '', 'Waiting');
      progressBar.style.width = '18%';
      heading.textContent = 'Waking up Docker Desktop…';
      sub.textContent = 'Waiting for the local Docker engine to become ready.';
      btnPrimary.style.display = 'inline-flex';
      btnPrimary.textContent = 'Launch Docker Desktop';
      btnPrimary.onclick = async () => {
        btnPrimary.disabled = true;
        await invoke('start_docker_desktop').catch((e) => showAlert('err', String(e)));
        btnPrimary.disabled = false;
      };
      if (!bootStarted) {
        bootStarted = true;
        invoke('start_docker_desktop').catch(() => {});
      }
      return;
    }

    setStep('step-docker', 'is-done', 'Ready');

    if (st.docker_ram_gb > 0 && st.docker_ram_gb < 3.8) {
      showAlert(
        'warn',
        `Docker has ${st.docker_ram_gb} GB RAM allocated. At least 4 GB is recommended for PDF & embedding workloads.`
      );
    } else if (!st.port_8000_free && !st.app_ready) {
      setStep('step-app', 'is-error', 'Port busy');
      showAlert('err', 'Port 8000 is already in use by another application.');
      return;
    } else if (st.schema_mismatch) {
      setStep('step-app', 'is-error', 'Needs reset');
      showAlert(
        'err',
        'Your PostgreSQL volume uses an older incompatible schema. Click Reset Database below to reinitialize it cleanly.'
      );
      btnPrimary.style.display = 'inline-flex';
      btnPrimary.textContent = 'Reset Database & Start';
      btnPrimary.onclick = async () => {
        btnPrimary.disabled = true;
        await invoke('reset_database_volume').catch((e) => showAlert('err', String(e)));
        btnPrimary.disabled = false;
      };
      return;
    } else if (!(st.docker_ram_gb > 0 && st.docker_ram_gb < 3.8)) {
      showAlert(null, '');
    }

    const pgReady = pg && pg.status === 'running' && pg.health === 'healthy';
    const appStarting = app && app.status === 'running' && !st.app_ready;
    const mcpReady = worker?.status === 'running' && gw?.status === 'running';

    if (pgReady) setStep('step-db', 'is-done', 'Ready');
    else setStep('step-db', 'is-active', 'Starting');

    if (st.app_ready) setStep('step-app', 'is-done', 'Ready');
    else if (pgReady || appStarting) setStep('step-app', 'is-active', 'Starting');
    else setStep('step-app', '', 'Waiting');

    if (mcpReady && st.app_ready) setStep('step-mcp', 'is-done', 'Ready');
    else if (st.app_ready) setStep('step-mcp', 'is-active', 'Starting');
    else setStep('step-mcp', '', 'Waiting');

    if (st.app_ready) {
      progressBar.style.width = '100%';
      progressBar.classList.add('is-ready');
      logoStage.classList.add('is-ready');
      heading.textContent = "You're all set.";
      sub.textContent = 'Opening your local AcadMess library…';
      btnPrimary.style.display = 'none';
      btnRetry.style.display = 'none';
      btnOpenWeb.style.display = 'inline-flex';
      if (!navigated) {
        navigated = true;
        setTimeout(() => {
          splashRoot.classList.add('is-leaving');
          setTimeout(() => {
            invoke('open_web_app').catch(() => {});
          }, 320);
        }, 550);
      }
      return;
    }

    let pct = 28;
    if (pgReady) pct = 52;
    if (appStarting) pct = 74;
    progressBar.style.width = `${pct}%`;

    if (!bootStarted) {
      bootStarted = true;
      heading.textContent = 'Starting your workspace…';
      sub.textContent = 'Usually takes 10–20 seconds · First launch downloads Docker images.';
      btnPrimary.style.display = 'none';
      invoke('start_services').catch((e) => {
        showAlert('err', String(e));
        btnRetry.style.display = 'inline-flex';
      });
    } else if (pgReady) {
      heading.textContent = 'Warming up AcadMess…';
      sub.textContent = 'Running database checks and starting the AI retrieval engine.';
    }
  } catch (err) {
    showAlert('err', String(err));
    btnRetry.style.display = 'inline-flex';
  }
}

async function pollLoop() {
  await tick();
  if (!navigated) {
    setTimeout(pollLoop, 2500);
  }
}

pollLoop();
