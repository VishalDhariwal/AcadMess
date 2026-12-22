#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
ENV_FILE="$ROOT_DIR/.env.local"
TUNNEL_ENV="$ROOT_DIR/.env.tunnel"
DATA_DIR="$ROOT_DIR/local-data"
BACKUP_DIR="$ROOT_DIR/backups"

compose() {
  env -u POSTGRES_USER -u POSTGRES_PASSWORD -u POSTGRES_DB docker compose --project-directory "$ROOT_DIR" -p acadmess-local --profile database --profile app --env-file "$ENV_FILE" \
    -f "$ROOT_DIR/docker-compose.yml" -f "$ROOT_DIR/docker-compose.local.yml" "$@"
}

compose_tunnel() {
  if [[ -f "$TUNNEL_ENV" ]]; then
    env -u POSTGRES_USER -u POSTGRES_PASSWORD -u POSTGRES_DB docker compose --project-directory "$ROOT_DIR" -p acadmess-local --profile database --profile app --env-file "$ENV_FILE" \
      --env-file "$TUNNEL_ENV" -f "$ROOT_DIR/docker-compose.yml" \
      -f "$ROOT_DIR/docker-compose.local.yml" "$@"
  else
    compose "$@"
  fi
}

secret() {
  local value unique_count
  while :; do
    value="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
    unique_count="$(printf '%s' "$value" | fold -w1 | sort -u | wc -l | tr -d ' ')"
    (( unique_count >= 12 )) && { printf '%s' "$value"; return; }
  done
}

replace_env_value() {
  local key="$1" value="$2" temp_file
  temp_file="$(mktemp "$ENV_FILE.XXXXXX")"
  awk -F= -v key="$key" -v value="$value" '$1 == key { print key "=" value; next } { print }' "$ENV_FILE" > "$temp_file"
  chmod 600 "$temp_file"
  mv -f "$temp_file" "$ENV_FILE"
}

local_env_value() {
  local key="$1" value
  if declare -p "$key" >/dev/null 2>&1; then
    printf '%s' "${!key-}"
    return
  fi
  value="$(sed -n "s/^${key}=//p" "$ENV_FILE" | tail -n 1)"
  value="${value%$'\r'}"
  if [[ "${value:0:1}" == '"' && "${value: -1}" == '"' ]]; then value="${value:1:${#value}-2}"; fi
  if [[ "${value:0:1}" == "'" && "${value: -1}" == "'" ]]; then value="${value:1:${#value}-2}"; fi
  printf '%s' "$value"
}

save_ngrok_token() {
  local token="$1" temp_file
  temp_file="$(mktemp "$ENV_FILE.XXXXXX")"
  chmod 600 "$temp_file"
  awk '!/^[[:space:]]*(export[[:space:]]+)?NGROK_AUTHTOKEN[[:space:]]*=/' "$ENV_FILE" > "$temp_file"
  printf 'NGROK_AUTHTOKEN=%s\n' "$token" >> "$temp_file"
  chmod 600 "$temp_file"
  mv -f "$temp_file" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

write_tunnel_url() {
  local tunnel_url="$1" temp_file
  [[ "$tunnel_url" =~ ^https://([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}$ ]] || {
    echo "ERROR: Tunnel provider returned an invalid HTTPS base URL." >&2
    return 1
  }
  temp_file="$(mktemp "$TUNNEL_ENV.XXXXXX")"
  chmod 600 "$temp_file"
  printf 'ACADMESS_PUBLIC_BASE_URL=%s\n' "$tunnel_url" > "$temp_file"
  mv -f "$temp_file" "$TUNNEL_ENV"
  chmod 600 "$TUNNEL_ENV"
}

activate_tunnel_url() {
  local tunnel_url="$1"
  write_tunnel_url "$tunnel_url" || return 1
  if ! compose_tunnel up -d --force-recreate acadmess; then
    rm -f "$TUNNEL_ENV"
    stop_tunnel_providers
    compose up -d --force-recreate acadmess || true
    echo "ERROR: The tunnel started, but Acadmess could not load its public URL." >&2
    return 1
  fi
}

stop_tunnel_providers() {
  compose --profile local-tunnel --profile local-ngrok stop cloudflare-quick ngrok-local >/dev/null 2>&1 || true
  compose --profile local-tunnel --profile local-ngrok rm -sf cloudflare-quick ngrok-local >/dev/null 2>&1 || true
}

ensure_env() {
  if [[ ! -f "$ENV_FILE" ]]; then
    local db_secret session_secret
    db_secret="$(secret)"
    session_secret="$(secret)"
    cat >"$ENV_FILE" <<EOF
POSTGRES_USER=acadmess
POSTGRES_PASSWORD=$db_secret
POSTGRES_DB=acadmess
ACADMESS_DEPLOYMENT_MODE=local
ACADMESS_ENV_MODE=dev
ACADMESS_DEV_OWNER_MODE=false
ACADMESS_STDIO_OWNER_MODE=false
ACADMESS_ALLOW_SELF_SCOPE=false
ACADMESS_VISION_PROVIDER=noop
ACADMESS_STORAGE_BACKEND=local
ACADMESS_INGESTION_MODE=external
ACADMESS_EMBEDDING_MODEL=BAAI/bge-base-en-v1.5
ACADMESS_EMBEDDING_DEVICE=auto
ACADMESS_SESSION_SECRET=$session_secret
ACADMESS_PUBLIC_BASE_URL=http://localhost:8000
ACADMESS_HOST_PORT=8000
ACADMESS_GATEWAY_PORT=8001
ACADMESS_UID=$(id -u)
ACADMESS_GID=$(id -g)
ACADMESS_STORAGE_ROOT=/app/data/storage
ACADMESS_RENDER_TMP_DIR=/app/data/render_tmp
EOF
    chmod 600 "$ENV_FILE"
    echo "Generated local database and session secrets in .env.local"
  fi
  for key in POSTGRES_PASSWORD ACADMESS_SESSION_SECRET; do
    count="$(awk -F= -v key="$key" '$1 == key { count++ } END { print count + 0 }' "$ENV_FILE")"
    value="$(awk -F= -v key="$key" '$1 == key { sub(/\r$/, ""); value=substr($0, index($0, "=") + 1) } END { print value }' "$ENV_FILE")"
    if [[ "$count" -ne 1 || ! "$value" =~ ^[a-f0-9]{64}$ ]]; then
      echo "ERROR: $key must appear once as a 64-character generated hex secret in .env.local." >&2
      exit 1
    fi
    unique_count="$(printf '%s' "$value" | fold -w1 | sort -u | wc -l | tr -d ' ')"
    if (( unique_count < 12 )); then
      value="$(secret)"
      replace_env_value "$key" "$value"
      echo "Regenerated a low-diversity local $key without changing stored documents."
    fi
  done
  chmod 600 "$ENV_FILE"
}

sync_database_password() {
  local db_user db_password postgres_health sql
  db_user="$(sed -n 's/^POSTGRES_USER=//p' "$ENV_FILE" | tail -n 1 | tr -d '\r')"
  db_password="$(sed -n 's/^POSTGRES_PASSWORD=//p' "$ENV_FILE" | tail -n 1 | tr -d '\r')"
  [[ "$db_user" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || {
    echo "ERROR: POSTGRES_USER must be a simple PostgreSQL role name." >&2
    return 1
  }
  compose_tunnel up -d postgres libreoffice
  echo "Waiting for the local PostgreSQL service..."
  for _ in $(seq 1 60); do
    postgres_health="$(docker inspect --format '{{.State.Health.Status}}' acadmess-local-postgres 2>/dev/null || true)"
    [[ "$postgres_health" == healthy ]] && break
    sleep 2
  done
  [[ "${postgres_health:-}" == healthy ]] || {
    echo "ERROR: PostgreSQL did not become healthy; local data has not been changed." >&2
    return 1
  }
  sql="ALTER ROLE \"$db_user\" WITH PASSWORD '$db_password';"
  printf '%s\n' "$sql" | compose_tunnel exec -T postgres psql -v ON_ERROR_STOP=1 -U "$db_user" -d postgres >/dev/null || {
    echo "ERROR: Could not synchronize the PostgreSQL login with .env.local. The database volume and uploaded files were preserved." >&2
    echo "Check that POSTGRES_USER still names the original Local Edition database owner." >&2
    return 1
  }
}

detect_ingestion_workers() {
  local configured mem_bytes mem_gb
  configured="$(local_env_value ACADMESS_INGESTION_WORKERS)"
  if [[ -n "$configured" ]]; then
    export ACADMESS_INGESTION_WORKERS="$configured"
    echo "Using configured ACADMESS_INGESTION_WORKERS=$ACADMESS_INGESTION_WORKERS"
    return
  fi
  mem_bytes="$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)"
  if [[ "$mem_bytes" =~ ^[0-9]+$ ]] && (( mem_bytes >= 8589934592 )); then
    export ACADMESS_INGESTION_WORKERS=2
  else
    export ACADMESS_INGESTION_WORKERS=1
  fi
  mem_gb="$(awk "BEGIN { printf \"%.2f\", ${mem_bytes:-0} / 1073741824 }")"
  echo "Docker RAM: ${mem_gb} GB -> ACADMESS_INGESTION_WORKERS=${ACADMESS_INGESTION_WORKERS}"
}

start_services() {
  detect_ingestion_workers
  sync_database_password
  compose_tunnel up -d "$@"
}

open_browser() {
  if command -v open >/dev/null 2>&1; then open "http://localhost:8000" || true
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://localhost:8000" >/dev/null 2>&1 || true
  fi
}

start_local() {
  command -v docker >/dev/null 2>&1 || { echo "Install Docker Desktop or Docker Engine first." >&2; exit 1; }
  docker compose version >/dev/null
  ensure_env
  mkdir -p "$DATA_DIR/storage" "$DATA_DIR/render_tmp" "$DATA_DIR/hf_cache" \
    "$DATA_DIR/rapidocr_models"
  # Remove the old standalone ngrok agent; ngrok now runs in the app process.
  compose --profile local-ngrok stop ngrok-local >/dev/null 2>&1 || true
  compose --profile local-ngrok rm -sf ngrok-local >/dev/null 2>&1 || true
  start_services
  echo "Waiting for Acadmess services to become healthy..."
  for _ in $(seq 1 120); do
    health="$(docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>/dev/null || true)"
    [[ "$health" == healthy ]] && break
    sleep 2
  done
  [[ "${health:-}" == healthy ]] || { compose ps; echo "Web service did not become healthy." >&2; exit 1; }
  echo "Downloading/caching BGE embedding weights on first run (this may take a while)..."
  compose exec -T acadmess acadmess local model-warm
  if [[ -s "$DATA_DIR/.ngrok_token" || -n "$(local_env_value NGROK_AUTHTOKEN)" ]]; then
    echo "ngrok is configured; copy the live MCP URL at http://localhost:8000/ui/connect."
  else
    echo "For ChatGPT access, add an ngrok token at http://localhost:8000/ui/connect."
  fi
  echo
  echo "Acadmess is ready at http://localhost:8000 (no login required)"
  open_browser
  compose ps
}

stop_local() {
  ensure_env
  compose_tunnel --profile local-tunnel --profile local-ngrok down
  rm -f "$TUNNEL_ENV"
  echo "Acadmess Local stopped. Database and local files are preserved."
}

status_local() {
  ensure_env
  compose_tunnel --profile local-tunnel --profile local-ngrok ps
  docker inspect --format 'Web health: {{.State.Health.Status}}' acadmess-local-app 2>/dev/null || true
  echo "Dashboard: http://localhost:8000"
  if [[ -f "$TUNNEL_ENV" ]]; then
    tunnel_url="$(sed -n 's/^ACADMESS_PUBLIC_BASE_URL=//p' "$TUNNEL_ENV")"
    echo "MCP endpoint: $tunnel_url/mcp/"
  fi
}

backup_local() {
  ensure_env
  mkdir -p "$BACKUP_DIR"
  stamp="$(date +%Y%m%d-%H%M%S)"
  db_user="$(sed -n 's/^POSTGRES_USER=//p' "$ENV_FILE")"
  db_name="$(sed -n 's/^POSTGRES_DB=//p' "$ENV_FILE")"
  compose exec -T postgres pg_dump -U "$db_user" "$db_name" > "$BACKUP_DIR/acadmess-$stamp.sql"
  tar -czf "$BACKUP_DIR/acadmess-storage-$stamp.tar.gz" -C "$DATA_DIR" storage
  echo "Backup created in $BACKUP_DIR (database and uploaded files). Keep .env.local separately for restore."
}

update_local() {
  ensure_env
  compose_tunnel pull acadmess acadmess-worker libreoffice
  start_services
  echo "Local Edition images updated and services restarted. Database migrations run at app startup."
}

rebuild_local() {
  ensure_env
  mkdir -p "$DATA_DIR/storage" "$DATA_DIR/render_tmp" "$DATA_DIR/hf_cache" \
    "$DATA_DIR/rapidocr_models"
  start_services --build
  for _ in $(seq 1 120); do
    health="$(docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>/dev/null || true)"
    [[ "$health" == healthy ]] && { echo "Local source image rebuilt; Acadmess is ready at http://localhost:8000."; return; }
    sleep 2
  done
  compose_tunnel ps
  echo "Web service did not become healthy after rebuilding the local image." >&2
  return 1
}

reset_local() {
  ensure_env
  echo "This permanently deletes the Local Edition database, uploads, model cache, and local secrets."
  read -r -p "Type DELETE ALL LOCAL DATA to continue: " answer
  [[ "$answer" == "DELETE ALL LOCAL DATA" ]] || { echo "Reset cancelled."; return; }
  compose_tunnel --profile local-tunnel --profile local-ngrok down -v
  rm -f "$TUNNEL_ENV" "$ENV_FILE"
  rm -rf "$DATA_DIR"
  rm -rf "$BACKUP_DIR"
  echo "Local data removed. Run ./start.sh start to create a fresh installation."
}

tunnel_start() {
  ensure_env
  local ngrok_token tunnel_url
  ngrok_token="$(local_env_value NGROK_AUTHTOKEN)"
  stop_tunnel_providers
  rm -f "$TUNNEL_ENV"
  compose up -d mcp-gateway
  if [[ -n "$ngrok_token" || -s "$DATA_DIR/.ngrok_token" ]]; then
    compose up -d --force-recreate acadmess
    for _ in $(seq 1 90); do
      health="$(docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>/dev/null || true)"
      [[ "$health" == healthy ]] && break
      sleep 2
    done
    [[ "${health:-}" == healthy ]] || {
      echo "ERROR: Acadmess did not become healthy while starting the saved ngrok tunnel." >&2
      return 1
    }
    echo "Acadmess started its saved ngrok tunnel; copy the live MCP URL at http://localhost:8000/ui/connect."
    return 0
  fi

  if ! compose --profile local-tunnel up -d cloudflare-quick; then
    echo "ERROR: Could not start Cloudflare Quick Tunnel." >&2
    stop_tunnel_providers
    return 1
  fi
  tunnel_url=""
  for _ in $(seq 1 60); do
    tunnel_url="$(compose --profile local-tunnel logs cloudflare-quick 2>&1 | grep -Eo 'https://[A-Za-z0-9.-]+\.trycloudflare\.com' | tail -n 1 || true)"
    [[ -n "$tunnel_url" ]] && break
    sleep 2
  done
  if [[ -z "$tunnel_url" ]]; then
    echo "Cloudflare Quick Tunnel URL was not reported. Check logs." >&2
    stop_tunnel_providers
    return 1
  fi
  activate_tunnel_url "$tunnel_url"
  echo "Temporary MCP endpoint: $tunnel_url/mcp/"
  echo "Cloudflare Quick Tunnel is active until you run: ./start.sh tunnel-stop"
  echo "Only MCP and required OAuth paths pass through the local allowlist proxy."
}

ngrok_setup() {
  ensure_env
  echo "An ngrok account is required. Create a free account at https://ngrok.com and retrieve your authtoken at https://dashboard.ngrok.com/get-started/your-authtoken."
  echo "The free plan assigns your account's persistent domain automatically; no domain setting is needed."
  local token
  read -r -s -p "ngrok authtoken: " token
  echo
  [[ -n "$token" ]] || { echo "ERROR: An ngrok authtoken is required." >&2; return 2; }
  [[ "$token" != *[[:space:]]* ]] || { echo "ERROR: The ngrok authtoken cannot contain whitespace." >&2; return 2; }
  save_ngrok_token "$token"
  unset token
  tunnel_start
}

tunnel_stop() {
  ensure_env
  stop_tunnel_providers
  rm -f "$TUNNEL_ENV"
  compose up -d --force-recreate acadmess
  echo "Cloudflare tunnel stopped; a saved ngrok connection reconnects automatically. Dashboard: http://localhost:8000."
}

gateway_start() {
  ensure_env
  compose --profile local-gateway up -d mcp-gateway
  echo "Local MCP/OAuth allowlist proxy is available at http://localhost:8001/mcp/"
  echo "Use this local proxy as the target for an OpenAI Secure MCP Tunnel when your account supports it."
}

gateway_stop() {
  ensure_env
  compose --profile local-gateway stop mcp-gateway || true
  echo "Local MCP gateway stopped."
}

claude_config() {
  ensure_env
  local email="${2:-}"
  [[ "$email" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || {
    echo "Usage: ./start.sh claude-config owner@example.com" >&2
    exit 2
  }
  cat <<EOF
Add this entry to Claude Desktop's claude_desktop_config.json under mcpServers:
{
  "acadmess-local": {
    "command": "docker",
    "args": ["compose", "--project-directory", "$ROOT_DIR", "-p", "acadmess-local", "--env-file", "$ENV_FILE", "-f", "$ROOT_DIR/docker-compose.yml", "-f", "$ROOT_DIR/docker-compose.local.yml", "exec", "-T", "acadmess", "acadmess", "mcp", "serve", "--transport", "stdio", "--user-email", "$email"]
  }
}
EOF
}

COMMAND="${1:-start}"
case "$COMMAND" in
  start|up) start_local ;;
  stop) stop_local ;;
  status) status_local ;;
  update) update_local ;;
  rebuild) rebuild_local ;;
  backup) backup_local ;;
  reset) reset_local ;;
  tunnel-start) tunnel_start ;;
  tunnel-stop) tunnel_stop ;;
  ngrok-setup) ngrok_setup ;;
  gateway-start) gateway_start ;;
  gateway-stop) gateway_stop ;;
  claude-config) claude_config "$@" ;;
  help|-h|--help)
    cat <<'EOF'
Acadmess Local commands:
  ./start.sh start|up      Start services and open the dashboard
  ./start.sh stop          Stop services; keep all data
  ./start.sh status        Show service health and endpoints
  ./start.sh update        Pull latest Local Edition images
  ./start.sh rebuild      Build the app and worker from this source tree
  ./start.sh backup        Export PostgreSQL and uploaded files
  ./start.sh reset         Delete everything after typed confirmation
  ./start.sh tunnel-start  Start the configured MCP-only tunnel (ngrok or Cloudflare)
  ./start.sh tunnel-stop   Stop the tunnel and return to localhost mode
  ./start.sh ngrok-setup  Save an ngrok authtoken and start a permanent-domain tunnel
  ./start.sh gateway-start Start the local allowlist proxy for a managed secure tunnel
  ./start.sh gateway-stop  Stop the standalone MCP proxy
  ./start.sh claude-config <email>  Print a user-scoped Claude Desktop MCP entry
EOF
    ;;
  *) echo "Unknown command: $COMMAND (use ./start.sh help)" >&2; exit 2 ;;
esac
