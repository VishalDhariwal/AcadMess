#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

ENV_FILE="$ROOT_DIR/.env"
DATA_DIR="$ROOT_DIR/data"
PID_FILE="$DATA_DIR/acadmess.pid"
LOG_FILE="$DATA_DIR/acadmess.log"

mkdir -p "$DATA_DIR"

log() {
  printf '[acadmess] %s\n' "$*"
}

die() {
  printf '[acadmess] ERROR: %s\n' "$*" >&2
  exit 1
}

ensure_env_file() {
  if [[ ! -f "$ENV_FILE" ]]; then
    cp "$ROOT_DIR/.env.example" "$ENV_FILE"
    log "Created .env from .env.example"
  fi
}

read_env_value() {
  local key="$1"
  local default_val="${2:-}"
  python3 - "$ENV_FILE" "$key" "$default_val" <<'PY'
import sys
from pathlib import Path

env_path = Path(sys.argv[1])
key = sys.argv[2]
default = sys.argv[3]
if not env_path.is_file():
    print(default)
    raise SystemExit(0)

prefix = f"{key}="
for raw in env_path.read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    if line.startswith(prefix):
        print(line[len(prefix):].strip().strip('"').strip("'"))
        raise SystemExit(0)
print(default)
PY
}

set_env_value() {
  local key="$1"
  local value="$2"
  python3 - "$ENV_FILE" "$key" "$value" <<'PY'
import sys
from pathlib import Path

env_path = Path(sys.argv[1])
key = sys.argv[2]
value = sys.argv[3]
lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
prefix = f"{key}="
replaced = False
out = []
for line in lines:
    if line.lstrip().startswith(prefix):
        out.append(f"{key}={value}")
        replaced = True
    else:
        out.append(line)
if not replaced:
    out.append(f"{key}={value}")
env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
PY
}

ensure_local_db_password() {
  local password
  password="$(read_env_value POSTGRES_PASSWORD "")"
  if [[ -z "$password" || "$password" == "CHANGE_ME" || "$password" == "replace-me" ]]; then
    local existing_volume
    existing_volume="$(docker volume ls -q --filter label=com.docker.compose.volume=acadmess_pgdata 2>/dev/null || true)"
    if [[ -n "$existing_volume" ]]; then
      die "An existing PostgreSQL volume was found but POSTGRES_PASSWORD is unset. Set it to the current database password; bootstrap will not reset a persistent database."
    fi
    password="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    set_env_value POSTGRES_PASSWORD "$password"
    log "Generated a local PostgreSQL password in .env"
  fi
}

compose() {
  docker compose -f docker-compose.yml -f docker-compose.dev.yml "$@"
}

resolve_ngrok_token() {
  if [[ -n "${NGROK_AUTHTOKEN:-}" ]]; then
    return 0
  fi
  local from_env
  from_env="$(read_env_value NGROK_AUTHTOKEN "")"
  if [[ -n "$from_env" ]]; then
    export NGROK_AUTHTOKEN="$from_env"
    return 0
  fi
  local token
  token="$(python3 - <<'PY'
from pathlib import Path
import re

candidates = [
    Path.home() / "Library" / "Application Support" / "ngrok" / "ngrok.yml",
    Path.home() / ".config" / "ngrok" / "ngrok.yml",
]
for path in candidates:
    if path.is_file():
        m = re.search(r"^\s*authtoken:\s*([^\s#]+)", path.read_text(encoding="utf-8"), re.MULTILINE)
        if m:
            print(m.group(1).strip().strip('"').strip("'"))
            raise SystemExit(0)
PY
)"
  if [[ -z "$token" ]]; then
    die "No NGROK_AUTHTOKEN found. Run 'ngrok config add-authtoken <TOKEN>' once or pass --no-tunnel."
  fi
  export NGROK_AUTHTOKEN="$token"
}

resolve_cloudflare_token() {
  if [[ -n "${CLOUDFLARE_TUNNEL_TOKEN:-}" ]]; then
    return 0
  fi
  local from_env
  from_env="$(read_env_value CLOUDFLARE_TUNNEL_TOKEN "")"
  if [[ -n "$from_env" ]]; then
    export CLOUDFLARE_TUNNEL_TOKEN="$from_env"
    return 0
  fi
  die "CLOUDFLARE_TUNNEL_TOKEN is required for --tunnel cloudflare-named. Add it to .env."
}

fetch_ngrok_url() {
  python3 - <<'PY'
import json
import urllib.request

try:
    with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=2) as resp:
        data = json.loads(resp.read().decode("utf-8"))
except Exception:
    raise SystemExit(1)

for t in data.get("tunnels", []):
    url = t.get("public_url", "")
    if url.startswith("https://"):
        print(url.rstrip("/"))
        raise SystemExit(0)
raise SystemExit(1)
PY
}

wait_for_postgres() {
  local user db
  user="$(read_env_value POSTGRES_USER acadmess)"
  db="$(read_env_value POSTGRES_DB acadmess)"
  log "Waiting for PostgreSQL..."
  for _ in $(seq 1 30); do
    if docker exec acadmess-postgres pg_isready -U "$user" -d "$db" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  die "PostgreSQL did not become healthy in time."
}

wait_for_http() {
  local url="$1"
  local label="$2"
  for _ in $(seq 1 40); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  die "$label did not respond at $url in time. Check logs with ./bootstrap.sh logs"
}

stop_local_app() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE" || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      log "Stopping local Acadmess process (PID $pid)..."
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 1 15); do
        if ! kill -0 "$pid" 2>/dev/null; then
          break
        fi
        sleep 1
      done
      if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null || true
      fi
    fi
    rm -f "$PID_FILE"
  fi
}

is_local_app_running() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE" || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

cmd_up() {
  local mode="local"
  local tunnel_mode="ngrok"
  local build_app=false

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --docker) mode="docker" ;;
      --local-app) mode="local" ;;
      --no-tunnel) tunnel_mode="none" ;;
      --tunnel)
        shift
        [[ $# -gt 0 ]] || die "--tunnel requires one of: ngrok | cloudflare-named | none"
        tunnel_mode="$1"
        ;;
      --tunnel=*)
        tunnel_mode="${1#--tunnel=}"
        ;;
      --build) build_app=true ;;
      *) die "Unknown option for up: $1" ;;
    esac
    shift
  done

  case "$tunnel_mode" in
    ngrok|cloudflare-named|none) ;;
    *) die "Invalid --tunnel '$tunnel_mode'. Use: ngrok | cloudflare-named | none" ;;
  esac

  ensure_env_file
  ensure_local_db_password
  export ACADMESS_UID="${ACADMESS_UID:-$(id -u)}"
  export ACADMESS_GID="${ACADMESS_GID:-$(id -g)}"
  stop_local_app

  # If port 8080 is held by a stray manually started acadmess/ngrok-related server, warn clearly.
  if lsof -nP -iTCP:8080 -sTCP:LISTEN >/dev/null 2>&1; then
    if docker ps --format '{{.Names}}' | grep -qx 'acadmess-app'; then
      compose --profile app stop acadmess acadmess-worker >/dev/null
    else
      die "Port 8080 is already in use by another process. Stop it (lsof -i :8080) and retry."
    fi
  fi

  if [[ "$mode" == "docker" ]]; then
    compose up -d postgres
  else
    compose up -d postgres libreoffice
  fi
  wait_for_postgres

  local public_url="http://127.0.0.1:8080"
  if [[ "$tunnel_mode" == "ngrok" ]]; then
    compose --profile cloudflare stop cloudflared >/dev/null 2>&1 || true
    resolve_ngrok_token
    if [[ "$mode" == "docker" ]]; then
      export ACADMESS_NGROK_TARGET="acadmess:8080"
    else
      export ACADMESS_NGROK_TARGET="host.docker.internal:8080"
    fi
    log "Starting ngrok tunnel container..."
    compose --profile tunnel up -d ngrok
    local detected=""
    for _ in $(seq 1 25); do
      if detected="$(fetch_ngrok_url 2>/dev/null)"; then
        break
      fi
      sleep 1
    done
    [[ -n "$detected" ]] || die "Could not obtain public HTTPS URL from ngrok (127.0.0.1:4040)."
    public_url="$detected"
  elif [[ "$tunnel_mode" == "cloudflare-named" ]]; then
    compose --profile tunnel stop ngrok >/dev/null 2>&1 || true
    resolve_cloudflare_token
    public_url="$(read_env_value ACADMESS_PUBLIC_BASE_URL "")"
    if [[ -z "$public_url" || "$public_url" == http://127.0.0.1* || "$public_url" == http://localhost* ]]; then
      die "Set ACADMESS_PUBLIC_BASE_URL=https://<your-named-tunnel-domain> in .env before using --tunnel cloudflare-named."
    fi
    public_url="${public_url%/}"
    log "Starting Cloudflare Named Tunnel container for $public_url..."
    compose --profile cloudflare up -d cloudflared
  else
    compose --profile tunnel stop ngrok >/dev/null 2>&1 || true
    compose --profile cloudflare stop cloudflared >/dev/null 2>&1 || true
  fi

  set_env_value "ACADMESS_PUBLIC_BASE_URL" "$public_url"
  log "ACADMESS_PUBLIC_BASE_URL set to $public_url"

  if [[ "$tunnel_mode" != "none" && "$(read_env_value ACADMESS_DEV_OWNER_MODE false)" == "true" ]]; then
    die "ACADMESS_DEV_OWNER_MODE cannot be enabled with a public tunnel. Disable it before exposing Acadmess."
  fi

  if [[ "$mode" == "docker" ]]; then
    if [[ "$build_app" == "true" ]]; then
      compose --profile app up -d --build acadmess acadmess-worker
    else
      compose --profile app up -d acadmess acadmess-worker
    fi
    wait_for_http "http://127.0.0.1:8080/healthz" "Acadmess container"
  else
    local db_user db_password db_name db_port
    db_user="$(read_env_value POSTGRES_USER acadmess)"
    db_password="$(read_env_value POSTGRES_PASSWORD "")"
    db_name="$(read_env_value POSTGRES_DB acadmess)"
    db_port="$(read_env_value POSTGRES_PORT 5433)"
    export ACADMESS_DATABASE_URL="postgresql+psycopg://${db_user}:${db_password}@127.0.0.1:${db_port}/${db_name}"
    log "Applying database migrations..."
    uv run alembic upgrade head
    local bind_host="127.0.0.1"
    if [[ "$tunnel_mode" != "none" ]]; then
      # Bind 127.0.0.1 first; Docker Desktop routes host.docker.internal to host loopback/gateway.
      bind_host="${ACADMESS_LOCAL_BIND_HOST:-127.0.0.1}"
    fi
    log "Starting local Acadmess with Apple MPS/auto device (logs: data/acadmess.log)..."
    nohup uv run acadmess api serve --host "$bind_host" --port 8080 >"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
    wait_for_http "http://127.0.0.1:8080/healthz" "Local Acadmess server"
  fi

  if [[ "$tunnel_mode" != "none" ]]; then
    wait_for_http "$public_url/healthz" "Public tunnel URL ($tunnel_mode)"
  fi

  local org_mode
  org_mode="$(read_env_value ACADMESS_ORG_MODE false)"
  if [[ "$org_mode" == "true" ]]; then
    log "Verifying live OAuth 2.1 + MCP endpoints..."
    uv run python evals/verify_oauth_live.py --base-url "$public_url"
  fi

  printf '\n'
  log "Stack is UP ($mode mode, tunnel=$tunnel_mode)"
  printf '  Unified Portal:    http://127.0.0.1:8080/\n'
  if [[ "$org_mode" == "true" ]]; then
    printf '  Sign In / Sign Up: http://127.0.0.1:8080/login  (/signup)\n'
  fi
  printf '  Public Base URL:   %s\n' "$public_url"
  printf '  ChatGPT MCP URL:   %s/mcp/\n' "$public_url"
}

cmd_down() {
  stop_local_app
  log "Stopping Docker containers..."
  compose --profile tunnel --profile cloudflare --profile app down
  log "All Acadmess services stopped."
}

cmd_restart() {
  cmd_down
  cmd_up "$@"
}

cmd_status() {
  ensure_env_file
  printf '=== Docker Services ===\n'
  compose --profile tunnel --profile cloudflare --profile app ps
  printf '\n=== Local App Process ===\n'
  if is_local_app_running; then
    printf 'Running natively (PID %s)\n' "$(cat "$PID_FILE")"
  elif docker ps --format '{{.Names}}' | grep -qx 'acadmess-app'; then
    printf 'Running in Docker container (acadmess-app)\n'
  else
    printf 'Not running\n'
  fi
  printf '\n=== Endpoints ===\n'
  printf 'ACADMESS_PUBLIC_BASE_URL=%s\n' "$(read_env_value ACADMESS_PUBLIC_BASE_URL http://127.0.0.1:8080)"
  if curl -fsS http://127.0.0.1:8080/healthz >/dev/null 2>&1; then
    printf 'Local /healthz:  OK\n'
  else
    printf 'Local /healthz:  DOWN\n'
  fi
  local nurl=""
  if nurl="$(fetch_ngrok_url 2>/dev/null)"; then
    printf 'Active ngrok:    %s (MCP: %s/mcp/)\n' "$nurl" "$nurl"
  else
    printf 'Active ngrok:    none\n'
  fi
}

cmd_logs() {
  local target="${1:-app}"
  case "$target" in
    app)
      if is_local_app_running && [[ -f "$LOG_FILE" ]]; then
        tail -n 100 -f "$LOG_FILE"
      else
        compose --profile app logs -f acadmess acadmess-worker
      fi
      ;;
    postgres|libreoffice|ngrok|cloudflared)
      compose --profile tunnel --profile cloudflare logs -f "$target"
      ;;
    *)
      die "Unknown log target '$target'. Use: app | postgres | libreoffice | ngrok | cloudflared"
      ;;
  esac
}

cmd_verify() {
  ensure_env_file
  local base_url
  base_url="$(read_env_value ACADMESS_PUBLIC_BASE_URL http://127.0.0.1:8080)"
  uv run python evals/verify_oauth_live.py --base-url "$base_url" "$@"
}

cmd_help() {
  cat <<'EOF'
Usage: ./bootstrap.sh <command> [options]

Commands:
  up [--tunnel ngrok|cloudflare-named|none] [--no-tunnel] [--docker [--build]]
      Start PostgreSQL, LibreOffice, optional tunnel (ngrok default,
      cloudflare-named via CLOUDFLARE_TUNNEL_TOKEN, or none/--no-tunnel),
      update ACADMESS_PUBLIC_BASE_URL in .env, start Acadmess (native
      macOS MPS by default, or inside Docker with --docker), and verify OAuth.
  down
      Stop local Acadmess and all Docker containers.
  restart [up options]
      Run down followed by up.
  status
      Show container, local process, and live tunnel/health status.
  logs [app|postgres|libreoffice|ngrok|cloudflared]
      Follow service logs (default: app).
  verify [verify_oauth_live.py flags]
      Run OAuth 2.1 + DCR + MCP smoke check against ACADMESS_PUBLIC_BASE_URL.
EOF
}

CMD="${1:-help}"
if [[ $# -gt 0 ]]; then
  shift
fi

case "$CMD" in
  up) cmd_up "$@" ;;
  down) cmd_down ;;
  restart) cmd_restart "$@" ;;
  status) cmd_status ;;
  logs) cmd_logs "$@" ;;
  verify) cmd_verify "$@" ;;
  help|-h|--help) cmd_help ;;
  *) die "Unknown command '$CMD'. Run ./bootstrap.sh help" ;;
esac
