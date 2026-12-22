param(
  [ValidateSet('start','up','stop','status','update','rebuild','backup','reset','tunnel-start','tunnel-stop','ngrok-setup','gateway-start','gateway-stop','claude-config','help')]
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
  do {
    $bytes = [byte[]]::new(32)
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $secret = ([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant()
  } while (@($secret.ToCharArray() | Select-Object -Unique).Count -lt 12)
  return $secret
}
function Get-LocalEnvValue([string]$Key) {
  if (-not (Test-Path $EnvFile)) { return '' }
  foreach ($raw in Get-Content $EnvFile) {
    $line = $raw.Trim()
    if (-not $line -or $line.StartsWith('#')) { continue }
    if ($line -match "^(?:export\s+)?$([regex]::Escape($Key))\s*=\s*(.*)$") {
      $val = $Matches[1].Trim()
      if (($val.StartsWith('"') -and $val.EndsWith('"')) -or ($val.StartsWith("'") -and $val.EndsWith("'"))) {
        $val = $val.Substring(1, $val.Length - 2)
      }
      return $val
    }
  }
  return ''
}
function Write-UnixFile([string]$Path, [string]$Content) {
  [System.IO.File]::WriteAllText($Path, ($Content -replace "`r`n", "`n"), [System.Text.UTF8Encoding]::new($false))
}
function Save-NgrokToken([string]$Token) {
  $cleanToken = ($Token -replace '[\x00-\x1F\x7F]', '').Trim()
  $lines = @()
  if (Test-Path $EnvFile) {
    $lines = Get-Content $EnvFile | Where-Object { $_ -notmatch '^\s*(export\s+)?NGROK_AUTHTOKEN\s*=' } | ForEach-Object { $_.TrimEnd("`r") }
  }
  $lines += "NGROK_AUTHTOKEN=$cleanToken"
  Write-UnixFile $EnvFile (($lines -join "`n") + "`n")
}
function Ensure-Env {
  if (-not (Test-Path $EnvFile)) {
    $content = @"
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
"@
    Write-UnixFile $EnvFile ($content + "`n")
    Write-Host 'Generated local database and session secrets in .env.local'
  }
  $envText = (Get-Content -Raw $EnvFile) -replace "`r`n", "`n"
  foreach ($key in @('POSTGRES_PASSWORD','ACADMESS_SESSION_SECRET')) {
    $secretMatches = [regex]::Matches($envText, "(?m)^$key=([^`r`n]*)$")
    if ($secretMatches.Count -ne 1 -or $secretMatches[0].Groups[1].Value -cnotmatch '^[a-f0-9]{64}$') {
      throw "$key must appear once as a 64-character generated hex secret in .env.local. Secret values are never printed."
    }
    $uniqueChars = @($secretMatches[0].Groups[1].Value.ToCharArray() | Select-Object -Unique).Count
    if ($uniqueChars -lt 12) {
      $replacement = "$key=$(Get-Secret)"
      $lines = @(Get-Content $EnvFile)
      for ($i=0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^$([regex]::Escape($key))=") { $lines[$i] = $replacement }
      }
      Write-UnixFile $EnvFile (($lines -join "`n") + "`n")
      Write-Host "Regenerated a low-diversity local $key without changing stored documents."
    }
  }
}
function Invoke-ComposeCommand {
  param([string[]]$ComposeArgs, [string]$InputText = $null)
  $savedEnv = @{}
  foreach ($key in @('POSTGRES_USER','POSTGRES_PASSWORD','POSTGRES_DB')) {
    $savedEnv[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
    [Environment]::SetEnvironmentVariable($key, $null, 'Process')
  }
  try {
    if ($null -ne $InputText) { $InputText | & docker compose @ComposeArgs }
    else { & docker compose @ComposeArgs }
    if ($LASTEXITCODE -ne 0) { throw "docker compose failed ($LASTEXITCODE)" }
  } finally {
    foreach ($key in $savedEnv.Keys) { [Environment]::SetEnvironmentVariable($key, $savedEnv[$key], 'Process') }
  }
}
function Invoke-Compose {
  param([string[]]$ComposeArgs, [string]$InputText = $null)
  $invokeArgs = @('--project-directory',$Root,'-p','acadmess-local','--profile','database','--profile','app','--env-file',$EnvFile,'-f',(Join-Path $Root 'docker-compose.yml'),'-f',(Join-Path $Root 'docker-compose.local.yml')) + $ComposeArgs
  Invoke-ComposeCommand $invokeArgs $InputText
}
function Invoke-TunnelCompose {
  param([string[]]$ComposeArgs, [string]$InputText = $null)
  if (Test-Path $TunnelEnv) {
    $invokeArgs = @('--project-directory',$Root,'-p','acadmess-local','--profile','database','--profile','app','--env-file',$EnvFile,'--env-file',$TunnelEnv,'-f',(Join-Path $Root 'docker-compose.yml'),'-f',(Join-Path $Root 'docker-compose.local.yml')) + $ComposeArgs
    Invoke-ComposeCommand $invokeArgs $InputText
  } else { Invoke-Compose $ComposeArgs $InputText }
}

function Sync-LocalDatabasePassword {
  $dbUser = Get-LocalEnvValue 'POSTGRES_USER'
  if (-not $dbUser) { $dbUser = 'acadmess' }
  $dbPassword = Get-LocalEnvValue 'POSTGRES_PASSWORD'
  if ($dbUser -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') { throw 'POSTGRES_USER must be a simple PostgreSQL role name.' }
  Invoke-TunnelCompose @('up','-d','postgres','libreoffice')
  Write-Host 'Waiting for the local PostgreSQL service...'
  $postgresHealth = ''
  for ($i=0; $i -lt 60 -and $postgresHealth -ne 'healthy'; $i++) {
    $postgresHealth = docker inspect --format '{{.State.Health.Status}}' acadmess-local-postgres 2>$null
    if ($postgresHealth -ne 'healthy') { Start-Sleep -Seconds 2 }
  }
  if ($postgresHealth -ne 'healthy') { throw 'PostgreSQL did not become healthy; local data has not been changed.' }
  $sql = "ALTER ROLE `"$dbUser`" WITH PASSWORD '$dbPassword';"
  try {
    Invoke-TunnelCompose @('exec','-T','postgres','psql','-v','ON_ERROR_STOP=1','-U',$dbUser,'-d','postgres') $sql | Out-Null
  } catch {
    throw 'Could not synchronize the PostgreSQL login with .env.local. The database volume and uploaded files were preserved. Confirm POSTGRES_USER still names the original Local Edition database owner.'
  }
}

function Resolve-IngestionWorkers {
  $configured = [Environment]::GetEnvironmentVariable('ACADMESS_INGESTION_WORKERS', 'Process')
  if (-not $configured) { $configured = Get-LocalEnvValue 'ACADMESS_INGESTION_WORKERS' }
  if ($configured) {
    [Environment]::SetEnvironmentVariable('ACADMESS_INGESTION_WORKERS', $configured, 'Process')
    Write-Host "Using configured ACADMESS_INGESTION_WORKERS=$configured"
    return
  }
  $memBytes = 0L
  try {
    $rawMem = (docker info --format '{{.MemTotal}}' 2>$null | Out-String).Trim()
    [void][int64]::TryParse($rawMem, [ref]$memBytes)
  } catch {}
  $workers = if ($memBytes -ge 8589934592) { '2' } else { '1' }
  [Environment]::SetEnvironmentVariable('ACADMESS_INGESTION_WORKERS', $workers, 'Process')
  $memGb = [math]::Round($memBytes / 1GB, 2)
  Write-Host "Docker RAM: ${memGb} GB -> ACADMESS_INGESTION_WORKERS=$workers"
}

function Start-LocalServices {
  param([switch]$Build)
  Resolve-IngestionWorkers
  Sync-LocalDatabasePassword
  $composeArgs = @('up','-d')
  if ($Build) { $composeArgs += '--build' }
  Invoke-TunnelCompose $composeArgs
}
function Stop-TunnelProviders {
  try { Invoke-Compose @('--profile','local-tunnel','--profile','local-ngrok','stop','cloudflare-quick','ngrok-local') 2>$null | Out-Null } catch {}
  try { Invoke-Compose @('--profile','local-tunnel','--profile','local-ngrok','rm','-sf','cloudflare-quick','ngrok-local') 2>$null | Out-Null } catch {}
}
function Start-Tunnel {
  Ensure-Env
  $ngrokToken = Get-LocalEnvValue 'NGROK_AUTHTOKEN'
  Stop-TunnelProviders
  Remove-Item $TunnelEnv -Force -ErrorAction SilentlyContinue
  Invoke-Compose @('up','-d','mcp-gateway')
  $uiTokenFile = Join-Path $DataDir '.ngrok_token'
  if ($ngrokToken -or ((Test-Path $uiTokenFile) -and ((Get-Item $uiTokenFile).Length -gt 0))) {
    Invoke-Compose @('up','-d','--force-recreate','acadmess')
    $ready = $false
    for ($i=0; $i -lt 90; $i++) {
      $health = docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>$null
      if ($health -eq 'healthy') { $ready = $true; break }
      Start-Sleep -Seconds 2
    }
    if (-not $ready) { throw 'Acadmess did not become healthy while starting the saved ngrok tunnel.' }
    Write-Host 'Acadmess started its saved ngrok tunnel; copy the live MCP URL at http://localhost:8000/ui/connect.'
    return
  }

  Invoke-Compose @('--profile','local-tunnel','up','-d','cloudflare-quick')
  $url = $null
  for ($i=0; $i -lt 60 -and -not $url; $i++) {
    $logs = Invoke-Compose @('--profile','local-tunnel','logs','cloudflare-quick') 2>&1 | Out-String
    if ($logs -match 'https://[A-Za-z0-9.-]+\.trycloudflare\.com') { $url = $Matches[0] } else { Start-Sleep -Seconds 2 }
  }
  if (-not $url) { Stop-TunnelProviders; throw 'Cloudflare Quick Tunnel did not report a URL. Check docker compose logs cloudflare-quick.' }
  Write-UnixFile $TunnelEnv "ACADMESS_PUBLIC_BASE_URL=$url`n"
  Invoke-TunnelCompose @('up','-d','--force-recreate','acadmess')
  Write-Host "Temporary MCP endpoint: $url/mcp/"
  Write-Host 'Cloudflare Quick Tunnel is active until you run: .\start.ps1 tunnel-stop'
  Write-Host 'Only MCP and required OAuth paths pass through the local allowlist proxy.'
}

if ($Command -ne 'help') {
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop with WSL 2 first.' }
  docker compose version | Out-Null
}
switch ($Command) {
  { $_ -in 'start','up' } {
    Ensure-Env
    New-Item -ItemType Directory -Force -Path (Join-Path $DataDir 'storage'),(Join-Path $DataDir 'render_tmp'),(Join-Path $DataDir 'hf_cache'),(Join-Path $DataDir 'rapidocr_models') | Out-Null
    try { Invoke-Compose @('--profile','local-ngrok','stop','ngrok-local') 2>$null | Out-Null } catch {}
    try { Invoke-Compose @('--profile','local-ngrok','rm','-sf','ngrok-local') 2>$null | Out-Null } catch {}
    Start-LocalServices
    $ready = $false
    for ($i=0; $i -lt 120; $i++) {
      $health = docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>$null
      if ($health -eq 'healthy') { $ready = $true; break }
      Start-Sleep -Seconds 2
    }
    if (-not $ready) { Invoke-Compose @('ps'); throw 'Web service did not become healthy.' }
    Write-Host 'Downloading/caching BGE embedding weights (may take a while)...'
    Invoke-Compose @('exec','-T','acadmess','acadmess','local','model-warm')
    if ((Get-LocalEnvValue 'NGROK_AUTHTOKEN') -or ((Test-Path (Join-Path $DataDir '.ngrok_token')) -and ((Get-Item (Join-Path $DataDir '.ngrok_token')).Length -gt 0))) {
      Write-Host 'ngrok is configured; copy the live MCP URL at http://localhost:8000/ui/connect.'
    } else {
      Write-Host 'For ChatGPT access, add an ngrok token at http://localhost:8000/ui/connect.'
    }
    Write-Host 'Acadmess is ready at http://localhost:8000 (no login required)'
    Start-Process 'http://localhost:8000'
    Invoke-Compose @('ps')
  }
  stop { Ensure-Env; Invoke-TunnelCompose @('--profile','local-tunnel','--profile','local-ngrok','down'); Remove-Item $TunnelEnv -Force -ErrorAction SilentlyContinue; Write-Host 'Stopped; data is preserved.' }
  status { Ensure-Env; Invoke-TunnelCompose @('--profile','local-tunnel','--profile','local-ngrok','ps'); docker inspect --format 'Web health: {{.State.Health.Status}}' acadmess-local-app 2>$null; Write-Host 'Dashboard: http://localhost:8000'; if (Test-Path $TunnelEnv) { $tunnelUrl = (Get-Content $TunnelEnv | Where-Object { $_ -like 'ACADMESS_PUBLIC_BASE_URL=*' }).Split('=',2)[1]; Write-Host "MCP endpoint: $tunnelUrl/mcp/" } }
  update { Ensure-Env; Invoke-TunnelCompose @('pull','acadmess','acadmess-worker','libreoffice'); Start-LocalServices; Write-Host 'Updated; migrations run during app startup.' }
  rebuild {
    Ensure-Env
    New-Item -ItemType Directory -Force -Path (Join-Path $DataDir 'storage'),(Join-Path $DataDir 'render_tmp'),(Join-Path $DataDir 'hf_cache'),(Join-Path $DataDir 'rapidocr_models') | Out-Null
    Start-LocalServices -Build
    $ready = $false
    for ($i=0; $i -lt 120; $i++) {
      $health = docker inspect --format '{{.State.Health.Status}}' acadmess-local-app 2>$null
      if ($health -eq 'healthy') { $ready = $true; break }
      Start-Sleep -Seconds 2
    }
    if (-not $ready) { Invoke-TunnelCompose @('ps'); throw 'Web service did not become healthy after rebuilding the local image.' }
    Write-Host 'Local source image rebuilt; Acadmess is ready at http://localhost:8000.'
  }
  backup {
    Ensure-Env
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $envText = (Get-Content -Raw $EnvFile) -replace "`r`n", "`n"
    $dbUser = [regex]::Match($envText,'(?m)^POSTGRES_USER=(.*)$').Groups[1].Value.Trim()
    $dbName = [regex]::Match($envText,'(?m)^POSTGRES_DB=(.*)$').Groups[1].Value.Trim()
    $dumpPath = Join-Path $BackupDir "acadmess-$stamp.sql"
    $writer = [System.IO.StreamWriter]::new($dumpPath,$false,[System.Text.UTF8Encoding]::new($false))
    try { Invoke-Compose @('exec','-T','postgres','pg_dump','-U',$dbUser,$dbName) | ForEach-Object { $writer.WriteLine($_) } }
    finally { $writer.Dispose() }
    Compress-Archive -Path (Join-Path $DataDir 'storage') -DestinationPath (Join-Path $BackupDir "acadmess-storage-$stamp.zip")
    Write-Host "Database and uploads exported in $BackupDir. Keep .env.local separately for restore."
  }
  reset {
    Ensure-Env
    Write-Host 'This permanently deletes the local database, files, model cache, and local secrets.'
    if ((Read-Host 'Type DELETE ALL LOCAL DATA to continue') -ne 'DELETE ALL LOCAL DATA') { Write-Host 'Reset cancelled.'; break }
    Invoke-TunnelCompose @('--profile','local-tunnel','--profile','local-ngrok','down','-v')
    Remove-Item $TunnelEnv,$EnvFile -Force -ErrorAction SilentlyContinue
    Remove-Item $DataDir -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host 'Local data removed. Run .\start.ps1 start for a fresh installation.'
  }
  tunnel-start { Start-Tunnel }
  tunnel-stop {
    Ensure-Env
    Stop-TunnelProviders
    Remove-Item $TunnelEnv -Force -ErrorAction SilentlyContinue
    Invoke-Compose @('up','-d','--force-recreate','acadmess')
    Write-Host 'Cloudflare tunnel stopped; a saved ngrok connection reconnects automatically. Dashboard: http://localhost:8000.'
  }
  ngrok-setup {
    Ensure-Env
    Write-Host 'Create a free account at https://ngrok.com and copy your authtoken from https://dashboard.ngrok.com/get-started/your-authtoken'
    $rawToken = Read-Host -Prompt 'Paste ngrok authtoken'
    $token = ($rawToken -replace '[\x00-\x1F\x7F]', '').Trim()
    if (-not $token -or $token -match '\s') { throw 'Invalid ngrok authtoken.' }
    Save-NgrokToken $token
    Write-Host 'Saved NGROK_AUTHTOKEN in .env.local'
    Start-Tunnel
  }
  gateway-start {
    Ensure-Env
    Invoke-Compose @('--profile','local-gateway','up','-d','mcp-gateway')
    Write-Host 'Local MCP/OAuth allowlist proxy: http://localhost:8001/mcp/'
    Write-Host 'Use this as the target for an OpenAI Secure MCP Tunnel when supported by your account.'
  }
  gateway-stop { Ensure-Env; Invoke-Compose @('--profile','local-gateway','stop','mcp-gateway'); Write-Host 'Local MCP gateway stopped.' }
  claude-config {
    Ensure-Env
    if ($args.Count -lt 1 -or $args[0] -notmatch '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$') { throw 'Usage: .\start.ps1 claude-config owner@example.com' }
    $email = $args[0]
    $composeArgs = @('--project-directory',$Root,'-p','acadmess-local','--env-file',$EnvFile,'-f',(Join-Path $Root 'docker-compose.yml'),'-f',(Join-Path $Root 'docker-compose.local.yml'),'exec','-T','acadmess','acadmess','mcp','serve','--transport','stdio','--user-email',$email)
    $config = @{ mcpServers = @{ 'acadmess-local' = @{ command = 'docker'; args = @('compose') + $composeArgs } } }
    Write-Host 'Add this entry to Claude Desktop under mcpServers:'
    $config | ConvertTo-Json -Depth 8
  }
  help { Write-Host 'Usage: .\start.ps1 start|up|stop|status|update|rebuild|backup|reset|tunnel-start|tunnel-stop|ngrok-setup|gateway-start|gateway-stop|claude-config <email>' }
}
