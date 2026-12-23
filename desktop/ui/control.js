const { invoke } = window.__TAURI__.core;

document.getElementById('btn-open-settings')?.addEventListener('click', () => {
  invoke('open_settings_window').catch(() => {});
});

let activeService = 'all';
const ctrlAlert = document.getElementById('ctrl-alert');
const svcList = document.getElementById('ctrl-svc-list');
const ramBadge = document.getElementById('ram-badge');
const tunnelStatus = document.getElementById('tunnel-status');
const logBox = document.getElementById('log-box');

function setAlert(kind, msg) {
  ctrlAlert.replaceChildren();
  if (!msg) return;
  const d = document.createElement('div');
  d.className = `alert alert-${kind}`;
  d.textContent = msg;
  ctrlAlert.appendChild(d);
}

async function refreshStatus() {
  try {
    const st = await invoke('get_status');
    ramBadge.textContent = st.docker_running
      ? `${Number(st.docker_ram_gb).toFixed(2)} GB`
      : 'Stopped';

    svcList.replaceChildren();
    for (const s of st.services || []) {
      const row = document.createElement('div');
      row.className = 'svc-row';
      const name = document.createElement('span');
      name.textContent = s.name;
      const pill = document.createElement('span');
      const isOk = s.status === 'running' && (s.health === 'healthy' || s.health === 'none');
      const isStarting = s.status === 'running' && s.health === 'starting';
      pill.className = 'pill ' + (isOk ? 'pill-ok' : isStarting ? 'pill-warn' : 'pill-err');
      pill.textContent = s.health !== 'none' ? `${s.status} (${s.health})` : s.status;
      row.append(name, pill);
      svcList.appendChild(row);
    }

    if (st.tunnel_mode === 'cloudflare') {
      tunnelStatus.textContent = st.tunnel_url
        ? `Cloudflare Quick Tunnel active: ${st.tunnel_url}/mcp/`
        : 'Cloudflare Quick Tunnel starting...';
    } else if (st.tunnel_mode === 'ngrok') {
      tunnelStatus.textContent = 'ngrok authtoken saved (managed in Connect AI page).';
    } else {
      tunnelStatus.textContent = 'No public tunnel active (localhost only).';
    }
  } catch (e) {
    setAlert('err', String(e));
  }
}

async function refreshLogs() {
  try {
    const text = await invoke('get_service_logs', { service: activeService, tail: 200 });
    logBox.textContent = text || '(no logs yet)';
    logBox.scrollTop = logBox.scrollHeight;
  } catch (e) {
    logBox.textContent = `Could not load logs: ${e}`;
  }
}

async function runAction(btn, fn, label) {
  btn.disabled = true;
  setAlert('ok', `${label}...`);
  try {
    const res = await fn();
    setAlert('ok', typeof res === 'string' && res ? res : `${label} complete.`);
    await refreshStatus();
    await refreshLogs();
  } catch (e) {
    setAlert('err', String(e));
  } finally {
    btn.disabled = false;
  }
}

document.getElementById('btn-open-web').addEventListener('click', () => invoke('open_web_app'));
document.getElementById('btn-start').addEventListener('click', (e) =>
  runAction(e.target, () => invoke('start_services'), 'Starting services')
);
document.getElementById('btn-restart').addEventListener('click', (e) =>
  runAction(e.target, () => invoke('restart_services'), 'Restarting services')
);
document.getElementById('btn-stop').addEventListener('click', (e) =>
  runAction(e.target, () => invoke('stop_services'), 'Stopping services')
);
document.getElementById('btn-cf-start').addEventListener('click', (e) =>
  runAction(e.target, () => invoke('enable_cloudflare_tunnel'), 'Starting Cloudflare tunnel')
);
document.getElementById('btn-tunnel-stop').addEventListener('click', (e) =>
  runAction(e.target, () => invoke('disable_tunnels'), 'Stopping tunnels')
);
document.getElementById('btn-refresh-logs').addEventListener('click', refreshLogs);
document.getElementById('btn-copy-logs').addEventListener('click', async () => {
  await navigator.clipboard.writeText(logBox.textContent || '');
  setAlert('ok', 'Logs copied to clipboard.');
});

document.querySelectorAll('#log-tabs .tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('#log-tabs .tab').forEach((t) => t.classList.remove('active'));
    tab.classList.add('active');
    activeService = tab.dataset.svc || 'all';
    refreshLogs();
  });
});

async function statusLoop() {
  await refreshStatus();
  setTimeout(statusLoop, 3000);
}

statusLoop();
refreshLogs();
