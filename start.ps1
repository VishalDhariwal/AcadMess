param(
  [ValidateSet('start','up','stop','status','update','backup','reset','tunnel-start','tunnel-stop','gateway-start','gateway-stop','claude-config','help')]
  [string]$Command = 'start'
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$EnvFile = Join-Path $Root '.env.local'
$TunnelEnv = Join-Path $Root '.env.tunnel'
$DataDir = Join-Path $Root 'local-data'
$BackupDir = Join-Path $Root 'backups'

function Get-Secret {
  $bytes = [byte[]]::new(32)
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($bytes)
  $rng.Dispose()
  return ([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant()
}
function Ensure-Env {
  if (-not (Test-Path $EnvFile)) {
    @"
POSTGRES_USER=acadmess
POSTGRES_PASSWORD=$(Get-Secret)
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
ACADMESS_SESSION_SECRET=$(Get-Secret)
ACADMESS_PUBLIC_BASE_URL=http://localhost:8000
ACADMESS_HOST_PORT=8000
ACADMESS_GATEWAY_PORT=8001
ACADMESS_UID=1000
ACADMESS_GID=1000
ACADMESS_STORAGE_ROOT=/app/data/storage
ACADMESS_RENDER_TMP_DIR=/app/data/render_tmp
"@ | Set-Content -Path $EnvFile -Encoding ascii
    Write-Host 'Generated local database and session secrets in .env.local'
  }
  $envText = Get-Content -Raw $EnvFile
  foreach ($key in @('POSTGRES_PASSWORD','ACADMESS_SESSION_SECRET')) {
    if ($envText -notmatch "(?m)^$key=([A-Za-z0-9_-]{32,})$") { throw "$key is missing or too short in .env.local" }
  }
}
function Invoke-Compose {
  param([Parameter(ValueFromRemainingArguments=$true)][string[]]$ComposeArgs)
  $invokeArgs = @('--project-directory',$Root,'-p','acadmess-local','--profile','database','--profile','app','--env-file',$EnvFile,'-f',(Join-Path $Root 'docker-compose.yml'),'-f',(Join-Path $Root 'docker-compose.local.yml')) + $ComposeArgs
  & docker compose @invokeArgs
  if ($LASTEXITCODE -ne 0) { throw "docker compose failed ($LASTEXITCODE)" }
}
function Invoke-TunnelCompose {
  param([Parameter(ValueFromRemainingArguments=$true)][string[]]$ComposeArgs)
  if (Test-Path $TunnelEnv) {
    $invokeArgs = @('--project-directory',$Root,'-p','acadmess-local','--profile','database','--profile','app','--env-file',$EnvFile,'--env-file',$TunnelEnv,'-f',(Join-Path $Root 'docker-compose.yml'),'-f',(Join-Path $Root 'docker-compose.local.yml')) + $ComposeArgs
    & docker compose @invokeArgs
    if ($LASTEXITCODE -ne 0) { throw "docker compose failed ($LASTEXITCODE)" }
  } else { Invoke-Compose @ComposeArgs }
}

if ($Command -ne 'help') {
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop with WSL 2 first.' }
  docker compose version | Out-Null
}
switch ($Command) {
  { $_ -in 'start','up' } {
    Ensure-Env
    New-Item -ItemType Directory -Force -Path (Join-Path $DataDir 'storage'),(Join-Path $DataDir 'render_tmp'),(Join-Path $DataDir 'hf_cache') | Out-Null
    Invoke-Compose up -d --build
    $ready = $false
    for ($i=0; $i -lt 120; $i++) {
      $health = docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>$null
      if ($health -eq 'healthy') { $ready = $true; break }
      Start-Sleep -Seconds 2
    }
    if (-not $ready) { Invoke-Compose ps; throw 'Web service did not become healthy.' }
    Write-Host 'Downloading/caching BGE embedding weights (may take a while)...'
    Invoke-Compose exec -T acadmess acadmess local model-warm
    Write-Host 'Acadmess is ready at http://localhost:8000 (no login required)'
    Start-Process 'http://localhost:8000'
    Invoke-Compose ps
  }
  stop { Ensure-Env; Invoke-TunnelCompose --profile local-tunnel down; Remove-Item $TunnelEnv -Force -ErrorAction SilentlyContinue; Write-Host 'Stopped; data is preserved.' }
  status { Ensure-Env; Invoke-TunnelCompose --profile local-tunnel ps; docker inspect --format 'Web health: {{.State.Health.Status}}' acadmess-local-app 2>$null; Write-Host 'Dashboard: http://localhost:8000'; if (Test-Path $TunnelEnv) { $tunnelUrl = (Get-Content $TunnelEnv | Where-Object { $_ -like 'ACADMESS_PUBLIC_BASE_URL=*' }).Split('=',2)[1]; Write-Host "Temporary MCP endpoint: $tunnelUrl/mcp/" } }
  update { Ensure-Env; Invoke-Compose build --pull acadmess acadmess-worker libreoffice; Invoke-Compose up -d --build; Write-Host 'Updated; migrations run during app startup.' }
  backup {
    Ensure-Env
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $envText = Get-Content -Raw $EnvFile
    $dbUser = [regex]::Match($envText,'(?m)^POSTGRES_USER=(.*)$').Groups[1].Value
    $dbName = [regex]::Match($envText,'(?m)^POSTGRES_DB=(.*)$').Groups[1].Value
    $dumpPath = Join-Path $BackupDir "acadmess-$stamp.sql"
    $writer = [System.IO.StreamWriter]::new($dumpPath,$false,[System.Text.UTF8Encoding]::new($false))
    try { Invoke-Compose exec -T postgres pg_dump -U $dbUser $dbName | ForEach-Object { $writer.WriteLine($_) } }
    finally { $writer.Dispose() }
    Compress-Archive -Path (Join-Path $DataDir 'storage') -DestinationPath (Join-Path $BackupDir "acadmess-storage-$stamp.zip")
    Write-Host "Database and uploads exported in $BackupDir. Keep .env.local separately for restore."
  }
  reset {
    Ensure-Env
    Write-Host 'This permanently deletes the local database, files, model cache, and local secrets.'
    if ((Read-Host 'Type DELETE ALL LOCAL DATA to continue') -ne 'DELETE ALL LOCAL DATA') { Write-Host 'Reset cancelled.'; break }
    Invoke-TunnelCompose --profile local-tunnel down -v
    Remove-Item $TunnelEnv,$EnvFile -Force -ErrorAction SilentlyContinue
    Remove-Item $DataDir -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host 'Local data removed. Run .\start.ps1 start for a fresh installation.'
  }
  tunnel-start {
    Ensure-Env
    Invoke-Compose --profile local-tunnel up -d mcp-gateway cloudflare-quick
    $url = $null
    for ($i=0; $i -lt 60 -and -not $url; $i++) {
      $logs = Invoke-Compose --profile local-tunnel logs cloudflare-quick 2>&1 | Out-String
      if ($logs -match 'https://[A-Za-z0-9.-]+\.trycloudflare\.com') { $url = $Matches[0] } else { Start-Sleep -Seconds 2 }
    }
    if (-not $url) { throw 'Cloudflare Quick Tunnel did not report a URL. Check docker compose logs cloudflare-quick.' }
    "ACADMESS_PUBLIC_BASE_URL=$url" | Set-Content -Path $TunnelEnv -Encoding ascii
    Invoke-TunnelCompose up -d --force-recreate acadmess
    Write-Host "Temporary MCP endpoint: $url/mcp/"
    Write-Host 'Tunnel is opt-in and exposes only MCP and required OAuth paths. Stop it with .\start.ps1 tunnel-stop'
  }
  tunnel-stop {
    Ensure-Env
    Invoke-TunnelCompose --profile local-tunnel stop cloudflare-quick mcp-gateway
    Remove-Item $TunnelEnv -Force -ErrorAction SilentlyContinue
    Invoke-Compose up -d --force-recreate acadmess
    Write-Host 'Tunnel stopped; dashboard remains at http://localhost:8000.'
  }
  gateway-start {
    Ensure-Env
    Invoke-Compose --profile local-gateway up -d mcp-gateway
    Write-Host 'Local MCP/OAuth allowlist proxy: http://localhost:8001/mcp/'
    Write-Host 'Use this as the target for an OpenAI Secure MCP Tunnel when supported by your account.'
  }
  gateway-stop { Ensure-Env; Invoke-Compose --profile local-gateway stop mcp-gateway; Write-Host 'Local MCP gateway stopped.' }
  claude-config {
    Ensure-Env
    if ($args.Count -lt 1 -or $args[0] -notmatch '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$') { throw 'Usage: .\start.ps1 claude-config owner@example.com' }
    $email = $args[0]
    $composeArgs = @('--project-directory',$Root,'-p','acadmess-local','--env-file',$EnvFile,'-f',(Join-Path $Root 'docker-compose.yml'),'-f',(Join-Path $Root 'docker-compose.local.yml'),'exec','-T','acadmess','acadmess','mcp','serve','--transport','stdio','--user-email',$email)
    $config = @{ mcpServers = @{ 'acadmess-local' = @{ command = 'docker'; args = @('compose') + $composeArgs } } }
    Write-Host 'Add this entry to Claude Desktop under mcpServers:'
    $config | ConvertTo-Json -Depth 8
  }
  help { Write-Host 'Usage: .\start.ps1 start|up|stop|status|update|backup|reset|tunnel-start|tunnel-stop|gateway-start|gateway-stop|claude-config <email>' }
}
