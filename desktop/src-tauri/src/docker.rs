use crate::env::{ensure_env_local, read_env_value, set_env_value};
use serde::Serialize;
use std::collections::HashMap;
use std::io::Write;
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::OnceLock;
use std::thread;
use std::time::Duration;

static DOCKER_BIN_CACHE: OnceLock<Option<PathBuf>> = OnceLock::new();

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

#[derive(Debug, Clone, Serialize)]
pub struct ServiceHealth {
    pub name: String,
    pub container: String,
    pub status: String,
    pub health: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct SystemStatus {
    pub docker_installed: bool,
    pub docker_running: bool,
    pub docker_ram_gb: f64,
    pub ingestion_workers: u32,
    pub port_8000_free: bool,
    pub app_ready: bool,
    pub schema_mismatch: bool,
    pub tunnel_mode: String,
    pub tunnel_url: Option<String>,
    pub services: Vec<ServiceHealth>,
    pub data_dir: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct DesktopSettings {
    pub deep_extraction: bool,
    pub slide_rendering: bool,
    pub reranker_enabled: bool,
    pub workers_mode: String,
    pub effective_workers: u32,
    pub docker_ram_gb: f64,
    pub docker_running: bool,
    pub data_dir: String,
    pub deep_image_pulled: bool,
    pub libreoffice_image_pulled: bool,
}

fn new_command(program: &str) -> Command {
    #[allow(unused_mut)]
    let mut cmd = Command::new(program);
    #[cfg(windows)]
    {
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd
}

pub fn resolve_docker_binary() -> Option<PathBuf> {
    DOCKER_BIN_CACHE
        .get_or_init(|| {
            if let Ok(out) = new_command("docker").arg("--version").output() {
                if out.status.success() {
                    return Some(PathBuf::from("docker"));
                }
            }

            #[cfg(target_os = "macos")]
            let candidates = [
                "/usr/local/bin/docker",
                "/opt/homebrew/bin/docker",
                "/Applications/Docker.app/Contents/Resources/bin/docker",
            ];
            #[cfg(target_os = "windows")]
            let candidates = [
                r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
                r"C:\ProgramData\DockerDesktop\version-bin\docker.exe",
            ];
            #[cfg(all(not(target_os = "macos"), not(target_os = "windows")))]
            let candidates = ["/usr/bin/docker", "/usr/local/bin/docker"];

            for path in candidates {
                let p = PathBuf::from(path);
                if p.exists() {
                    return Some(p);
                }
            }
            None
        })
        .clone()
}

pub fn is_docker_desktop_installed() -> bool {
    if resolve_docker_binary().is_some() {
        return true;
    }
    #[cfg(target_os = "macos")]
    return Path::new("/Applications/Docker.app").exists();
    #[cfg(target_os = "windows")]
    return Path::new(r"C:\Program Files\Docker\Docker\Docker Desktop.exe").exists();
    #[cfg(all(not(target_os = "macos"), not(target_os = "windows")))]
    return false;
}

pub fn is_docker_running() -> bool {
    let Some(docker) = resolve_docker_binary() else {
        return false;
    };
    new_command(&docker.to_string_lossy())
        .args(["info", "--format", "{{.ServerVersion}}"])
        .output()
        .map(|o| o.status.success())
        .unwrap_or(false)
}

pub fn launch_docker_desktop() -> Result<(), String> {
    #[cfg(target_os = "macos")]
    {
        if !Path::new("/Applications/Docker.app").exists() {
            return Err("Docker Desktop is not installed in /Applications.".to_string());
        }
        let status = new_command("open")
            .args(["-a", "Docker"])
            .status()
            .map_err(|e| format!("Failed to launch Docker Desktop: {e}"))?;
        if !status.success() {
            return Err("Could not open Docker Desktop.".to_string());
        }
        return Ok(());
    }
    #[cfg(target_os = "windows")]
    {
        let exe = r"C:\Program Files\Docker\Docker\Docker Desktop.exe";
        if !Path::new(exe).exists() {
            return Err("Docker Desktop is not installed.".to_string());
        }
        Command::new(exe)
            .spawn()
            .map_err(|e| format!("Failed to launch Docker Desktop: {e}"))?;
        return Ok(());
    }
    #[cfg(all(not(target_os = "macos"), not(target_os = "windows")))]
    {
        Err("Please start the Docker daemon manually on Linux.".to_string())
    }
}

pub fn get_docker_ram_gb() -> f64 {
    let Some(docker) = resolve_docker_binary() else {
        return 0.0;
    };
    let Ok(out) = new_command(&docker.to_string_lossy())
        .args(["info", "--format", "{{.MemTotal}}"])
        .output()
    else {
        return 0.0;
    };
    if !out.status.success() {
        return 0.0;
    }
    let raw = String::from_utf8_lossy(&out.stdout).trim().to_string();
    let bytes: u64 = raw.parse().unwrap_or(0);
    (bytes as f64) / (1024.0 * 1024.0 * 1024.0)
}

pub fn resolve_worker_count(ram_gb: f64) -> u32 {
    if ram_gb >= 8.0 {
        2
    } else {
        1
    }
}

fn compose_base_args(data_dir: &Path) -> Vec<String> {
    let mut args = vec![
        "compose".to_string(),
        "--project-directory".to_string(),
        data_dir.to_string_lossy().to_string(),
        "-p".to_string(),
        "acadmess-local".to_string(),
        "--profile".to_string(),
        "database".to_string(),
        "--profile".to_string(),
        "app".to_string(),
    ];
    if read_env_value(data_dir, "ACADMESS_RENDER_ENABLED").as_deref() == Some("true") {
        args.push("--profile".to_string());
        args.push("render".to_string());
    }
    args.extend([
        "--env-file".to_string(),
        data_dir.join(".env.local").to_string_lossy().to_string(),
    ]);
    let tunnel_env = data_dir.join(".env.tunnel");
    if tunnel_env.exists() {
        args.push("--env-file".to_string());
        args.push(tunnel_env.to_string_lossy().to_string());
    }
    args.push("-f".to_string());
    args.push(
        data_dir
            .join("docker-compose.yml")
            .to_string_lossy()
            .to_string(),
    );
    args
}

fn run_compose(data_dir: &Path, extra_args: &[&str]) -> Result<String, String> {
    let docker = resolve_docker_binary().ok_or_else(|| "Docker CLI not found.".to_string())?;
    let mut args = compose_base_args(data_dir);
    for a in extra_args {
        args.push((*a).to_string());
    }
    let ram_gb = get_docker_ram_gb();
    let workers = resolve_worker_count(ram_gb).to_string();

    let out = new_command(&docker.to_string_lossy())
        .args(&args)
        .env("ACADMESS_INGESTION_WORKERS", workers)
        .output()
        .map_err(|e| format!("Failed to execute docker compose: {e}"))?;

    if !out.status.success() {
        let stderr = String::from_utf8_lossy(&out.stderr);
        let stdout = String::from_utf8_lossy(&out.stdout);
        return Err(format!("{}\n{}", stdout.trim(), stderr.trim())
            .trim()
            .to_string());
    }
    Ok(String::from_utf8_lossy(&out.stdout).to_string())
}

fn inspect_container(docker: &Path, name: &str) -> (String, String) {
    let Ok(out) = new_command(&docker.to_string_lossy())
        .args([
            "inspect",
            "--format",
            "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
            name,
        ])
        .output()
    else {
        return ("stopped".to_string(), "none".to_string());
    };
    if !out.status.success() {
        return ("stopped".to_string(), "none".to_string());
    }
    let text = String::from_utf8_lossy(&out.stdout).trim().to_string();
    let mut parts = text.splitn(2, '|');
    let status = parts.next().unwrap_or("unknown").to_string();
    let health = parts.next().unwrap_or("none").to_string();
    (status, health)
}

pub fn check_port_8000_available() -> bool {
    TcpListener::bind("127.0.0.1:8000").is_ok()
}

fn detect_schema_mismatch(docker: &Path) -> bool {
    let Ok(out) = new_command(&docker.to_string_lossy())
        .args(["logs", "--tail", "40", "acadmess-local-app"])
        .output()
    else {
        return false;
    };
    let combined = format!(
        "{}\n{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    combined.contains("Can't locate revision identified by")
}

fn docker_info_snapshot(docker: &Path) -> Option<(String, f64)> {
    let out = new_command(&docker.to_string_lossy())
        .args(["info", "--format", "{{.ServerVersion}}|{{.MemTotal}}"])
        .output()
        .ok()?;
    if !out.status.success() {
        return None;
    }
    let text = String::from_utf8_lossy(&out.stdout).trim().to_string();
    let mut parts = text.splitn(2, '|');
    let version = parts.next().unwrap_or("").to_string();
    let bytes: u64 = parts.next().unwrap_or("0").parse().unwrap_or(0);
    let ram_gb = (bytes as f64) / (1024.0 * 1024.0 * 1024.0);
    Some((version, ram_gb))
}

fn inspect_containers_batch(docker: &Path, names: &[&str]) -> HashMap<String, (String, String)> {
    let mut map = HashMap::new();
    let mut args = vec![
        "inspect",
        "--format",
        "{{.Name}}|{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
    ];
    args.extend_from_slice(names);
    if let Ok(out) = new_command(&docker.to_string_lossy()).args(&args).output() {
        let text = String::from_utf8_lossy(&out.stdout);
        for line in text.lines() {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            let mut parts = trimmed.splitn(3, '|');
            let name = parts.next().unwrap_or("").trim_start_matches('/').to_string();
            let status = parts.next().unwrap_or("unknown").to_string();
            let health = parts.next().unwrap_or("none").to_string();
            if !name.is_empty() {
                map.insert(name, (status, health));
            }
        }
    }
    map
}

pub fn get_system_status(data_dir: &Path) -> SystemStatus {
    let docker_installed = is_docker_desktop_installed();
    let docker_bin = if docker_installed {
        resolve_docker_binary()
    } else {
        None
    };

    let info = docker_bin.as_deref().and_then(docker_info_snapshot);
    let docker_running = info.is_some();
    let ram_gb = info.as_ref().map(|(_, r)| *r).unwrap_or(0.0);
    let workers = resolve_worker_count(ram_gb);

    let mut services = Vec::new();
    let mut app_ready = false;
    let mut schema_mismatch = false;
    let mut tunnel_mode = "none".to_string();
    let mut tunnel_url = None;

    if docker_running {
        if let Some(docker) = docker_bin.as_deref() {
            let targets = [
                ("PostgreSQL", "acadmess-local-postgres"),
                ("AcadMess App", "acadmess-local-app"),
                ("Ingestion Worker", "acadmess-local-worker"),
                ("MCP Gateway", "acadmess-local-mcp-gateway"),
                ("LibreOffice", "acadmess-local-libreoffice"),
            ];
            let inspect_names = [
                "acadmess-local-postgres",
                "acadmess-local-app",
                "acadmess-local-worker",
                "acadmess-local-mcp-gateway",
                "acadmess-local-libreoffice",
                "acadmess-local-cloudflare-quick",
            ];
            let states = inspect_containers_batch(docker, &inspect_names);

            for (label, container) in targets {
                let (status, health) = states
                    .get(container)
                    .cloned()
                    .unwrap_or_else(|| ("stopped".to_string(), "none".to_string()));
                if container == "acadmess-local-app" && status == "running" && health == "healthy" {
                    app_ready = true;
                }
                services.push(ServiceHealth {
                    name: label.to_string(),
                    container: container.to_string(),
                    status,
                    health,
                });
            }
            if !app_ready {
                let app_running = states
                    .get("acadmess-local-app")
                    .map(|(s, _)| s == "running" || s == "restarting")
                    .unwrap_or(false);
                if app_running {
                    schema_mismatch = detect_schema_mismatch(docker);
                }
            }

            let cf_running = states
                .get("acadmess-local-cloudflare-quick")
                .map(|(s, _)| s == "running")
                .unwrap_or(false);
            let has_ngrok_token = read_env_value(data_dir, "NGROK_AUTHTOKEN").is_some()
                || data_dir.join("local-data/.ngrok_token").exists();
            if cf_running {
                tunnel_mode = "cloudflare".to_string();
                if let Ok(logs) = new_command(&docker.to_string_lossy())
                    .args(["logs", "--tail", "80", "acadmess-local-cloudflare-quick"])
                    .output()
                {
                    let text = format!(
                        "{}{}",
                        String::from_utf8_lossy(&logs.stdout),
                        String::from_utf8_lossy(&logs.stderr)
                    );
                    for word in text.split_whitespace() {
                        if word.starts_with("https://") && word.contains("trycloudflare.com") {
                            tunnel_url = Some(word.trim_end_matches('/').to_string());
                        }
                    }
                }
            } else if has_ngrok_token {
                tunnel_mode = "ngrok".to_string();
            }
        }
    }

    let app_starting_or_running = services
        .iter()
        .any(|s| s.container == "acadmess-local-app" && s.status == "running");

    let port_8000_free = if app_ready || app_starting_or_running {
        true
    } else {
        check_port_8000_available()
    };

    SystemStatus {
        docker_installed,
        docker_running,
        docker_ram_gb: (ram_gb * 100.0).round() / 100.0,
        ingestion_workers: workers,
        port_8000_free,
        app_ready,
        schema_mismatch,
        tunnel_mode,
        tunnel_url,
        services,
        data_dir: data_dir.to_string_lossy().to_string(),
    }
}

pub fn sync_postgres_and_start(data_dir: &Path) -> Result<(), String> {
    ensure_env_local(data_dir)?;
    let docker = resolve_docker_binary().ok_or_else(|| "Docker CLI not found.".to_string())?;

    // Start postgres first so we can sync DB password cleanly.
    run_compose(data_dir, &["up", "-d", "postgres"])?;

    for _ in 0..60 {
        let (_, health) = inspect_container(&docker, "acadmess-local-postgres");
        if health == "healthy" {
            break;
        }
        thread::sleep(Duration::from_secs(2));
    }
    let (_, pg_health) = inspect_container(&docker, "acadmess-local-postgres");
    if pg_health != "healthy" {
        return Err("PostgreSQL did not become healthy in time.".to_string());
    }

    let db_user = read_env_value(data_dir, "POSTGRES_USER").unwrap_or_else(|| "acadmess".into());
    let db_pass = read_env_value(data_dir, "POSTGRES_PASSWORD")
        .ok_or_else(|| "Missing POSTGRES_PASSWORD in .env.local".to_string())?;
    let sql = format!("ALTER ROLE \"{db_user}\" WITH PASSWORD '{db_pass}';");

    let mut args = compose_base_args(data_dir);
    for a in [
        "exec",
        "-T",
        "postgres",
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        &db_user,
        "-d",
        "postgres",
    ] {
        args.push(a.to_string());
    }
    let mut child = new_command(&docker.to_string_lossy())
        .args(&args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to sync Postgres role: {e}"))?;

    if let Some(mut stdin) = child.stdin.take() {
        let _ = stdin.write_all(sql.as_bytes());
    }
    let out = child
        .wait_with_output()
        .map_err(|e| format!("Postgres sync failed: {e}"))?;
    if !out.status.success() {
        return Err(
            "Could not synchronize PostgreSQL credentials with .env.local.".to_string(),
        );
    }

    // Bring up full stack (app, worker, mcp-gateway).
    run_compose(data_dir, &["up", "-d"])?;
    Ok(())
}

pub fn stop_stack(data_dir: &Path) -> Result<(), String> {
    if !is_docker_running() {
        return Ok(());
    }
    let _ = run_compose(
        data_dir,
        &[
            "--profile",
            "render",
            "--profile",
            "local-tunnel",
            "--profile",
            "local-ngrok",
            "stop",
        ],
    );
    Ok(())
}

pub fn restart_stack(data_dir: &Path) -> Result<(), String> {
    stop_stack(data_dir)?;
    sync_postgres_and_start(data_dir)
}

pub fn reset_database(data_dir: &Path) -> Result<(), String> {
    run_compose(
        data_dir,
        &[
            "--profile",
            "render",
            "--profile",
            "local-tunnel",
            "--profile",
            "local-ngrok",
            "down",
            "-v",
            "--remove-orphans",
        ],
    )?;
    sync_postgres_and_start(data_dir)
}

pub fn fetch_logs(data_dir: &Path, service: &str, tail: u32) -> Result<String, String> {
    let docker = resolve_docker_binary().ok_or_else(|| "Docker CLI not found.".to_string())?;
    let mut args = compose_base_args(data_dir);
    args.push("logs".to_string());
    args.push("--no-color".to_string());
    args.push("--tail".to_string());
    args.push(tail.to_string());
    if !service.is_empty() && service != "all" {
        args.push(service.to_string());
    }
    let out = new_command(&docker.to_string_lossy())
        .args(&args)
        .output()
        .map_err(|e| format!("Failed to read logs: {e}"))?;
    Ok(format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    ))
}

pub fn start_cloudflare_tunnel(data_dir: &Path) -> Result<String, String> {
    run_compose(data_dir, &["--profile", "local-tunnel", "up", "-d", "cloudflare-quick"])?;
    let docker = resolve_docker_binary().ok_or_else(|| "Docker CLI not found.".to_string())?;
    for _ in 0..30 {
        if let Ok(out) = new_command(&docker.to_string_lossy())
            .args(["logs", "--tail", "80", "acadmess-local-cloudflare-quick"])
            .output()
        {
            let text = format!(
                "{}{}",
                String::from_utf8_lossy(&out.stdout),
                String::from_utf8_lossy(&out.stderr)
            );
            for word in text.split_whitespace() {
                if word.starts_with("https://") && word.contains("trycloudflare.com") {
                    let url = word.trim_end_matches('/').to_string();
                    let _ = std::fs::write(
                        data_dir.join(".env.tunnel"),
                        format!("ACADMESS_PUBLIC_BASE_URL={url}\n"),
                    );
                    let _ = run_compose(data_dir, &["up", "-d", "--force-recreate", "acadmess"]);
                    return Ok(format!("{url}/mcp/"));
                }
            }
        }
        thread::sleep(Duration::from_secs(2));
    }
    Err("Cloudflare tunnel started, but URL was not detected yet.".to_string())
}

pub fn stop_tunnels(data_dir: &Path) -> Result<(), String> {
    let _ = run_compose(
        data_dir,
        &[
            "--profile",
            "local-tunnel",
            "--profile",
            "local-ngrok",
            "stop",
            "cloudflare-quick",
            "ngrok-local",
        ],
    );
    let _ = std::fs::remove_file(data_dir.join(".env.tunnel"));
    Ok(())
}

fn docker_image_exists(docker: &Path, image: &str) -> bool {
    new_command(&docker.to_string_lossy())
        .args(["image", "inspect", image])
        .output()
        .map(|o| o.status.success())
        .unwrap_or(false)
}

pub fn get_desktop_settings(data_dir: &Path) -> DesktopSettings {
    let _ = ensure_env_local(data_dir);
    let deep_extraction =
        read_env_value(data_dir, "ACADMESS_DEEP_ENABLED").as_deref() == Some("true")
            || read_env_value(data_dir, "ACADMESS_WORKER_IMAGE")
                .map(|v| v.contains("acadmess-deep"))
                .unwrap_or(false);
    let slide_rendering =
        read_env_value(data_dir, "ACADMESS_RENDER_ENABLED").as_deref() == Some("true");
    let reranker_enabled =
        read_env_value(data_dir, "ACADMESS_RERANKER_ENABLED").as_deref() == Some("true");
    let workers_mode =
        read_env_value(data_dir, "ACADMESS_WORKERS_MODE").unwrap_or_else(|| "auto".into());

    let docker_bin = resolve_docker_binary();
    let info = docker_bin.as_deref().and_then(docker_info_snapshot);
    let docker_running = info.is_some();
    let docker_ram_gb = info.as_ref().map(|(_, r)| *r).unwrap_or(0.0);

    let effective_workers = match workers_mode.as_str() {
        "1" => 1,
        "2" => 2,
        _ => resolve_worker_count(docker_ram_gb),
    };

    let (deep_image_pulled, libreoffice_image_pulled) = if docker_running {
        if let Some(docker) = docker_bin.as_deref() {
            (
                docker_image_exists(docker, "vi5ha1/acadmess-deep:latest"),
                docker_image_exists(docker, "vi5ha1/acadmess-libreoffice:latest"),
            )
        } else {
            (false, false)
        }
    } else {
        (false, false)
    };

    DesktopSettings {
        deep_extraction,
        slide_rendering,
        reranker_enabled,
        workers_mode,
        effective_workers,
        docker_ram_gb,
        docker_running,
        data_dir: data_dir.to_string_lossy().to_string(),
        deep_image_pulled,
        libreoffice_image_pulled,
    }
}

pub fn set_deep_extraction(data_dir: &Path, enabled: bool) -> Result<DesktopSettings, String> {
    let _ = ensure_env_local(data_dir);
    set_env_value(
        data_dir,
        "ACADMESS_DEEP_ENABLED",
        Some(if enabled { "true" } else { "false" }),
    )?;
    set_env_value(
        data_dir,
        "ACADMESS_WORKER_IMAGE",
        if enabled {
            Some("vi5ha1/acadmess-deep:latest")
        } else {
            None
        },
    )?;

    if let Some(docker) = resolve_docker_binary() {
        if enabled && docker_info_snapshot(&docker).is_some() && !docker_image_exists(&docker, "vi5ha1/acadmess-deep:latest") {
            let out = new_command(&docker.to_string_lossy())
                .args(["pull", "vi5ha1/acadmess-deep:latest"])
                .output()
                .map_err(|e| format!("Failed to pull vi5ha1/acadmess-deep:latest: {e}"))?;
            if !out.status.success() {
                let stderr = String::from_utf8_lossy(&out.stderr);
                return Err(format!("Failed to pull vi5ha1/acadmess-deep:latest: {stderr}"));
            }
        }
    }

    Ok(get_desktop_settings(data_dir))
}

pub fn set_slide_rendering(data_dir: &Path, enabled: bool) -> Result<DesktopSettings, String> {
    let _ = ensure_env_local(data_dir);
    set_env_value(
        data_dir,
        "ACADMESS_RENDER_ENABLED",
        Some(if enabled { "true" } else { "false" }),
    )?;

    Ok(get_desktop_settings(data_dir))
}

pub fn set_reranker_enabled(data_dir: &Path, enabled: bool) -> Result<DesktopSettings, String> {
    let _ = ensure_env_local(data_dir);
    set_env_value(
        data_dir,
        "ACADMESS_RERANKER_ENABLED",
        Some(if enabled { "true" } else { "false" }),
    )?;

    Ok(get_desktop_settings(data_dir))
}

pub fn set_workers_mode(data_dir: &Path, mode: &str) -> Result<DesktopSettings, String> {
    if !matches!(mode, "auto" | "1" | "2") {
        return Err("Invalid workers mode; expected auto, 1, or 2.".to_string());
    }
    let _ = ensure_env_local(data_dir);
    set_env_value(data_dir, "ACADMESS_WORKERS_MODE", Some(mode))?;

    let docker_ram_gb = resolve_docker_binary()
        .as_deref()
        .and_then(docker_info_snapshot)
        .map(|(_, r)| r)
        .unwrap_or(0.0);
    let workers = match mode {
        "1" => 1,
        "2" => 2,
        _ => resolve_worker_count(docker_ram_gb),
    };
    set_env_value(
        data_dir,
        "ACADMESS_INGESTION_WORKERS",
        Some(&workers.to_string()),
    )?;

    Ok(get_desktop_settings(data_dir))
}

pub fn open_data_folder(data_dir: &Path) -> Result<(), String> {
    let _ = std::fs::create_dir_all(data_dir);
    #[cfg(target_os = "macos")]
    {
        new_command("open")
            .arg(data_dir)
            .spawn()
            .map_err(|e| format!("Failed to open data folder: {e}"))?;
    }
    #[cfg(target_os = "windows")]
    {
        new_command("explorer")
            .arg(data_dir)
            .spawn()
            .map_err(|e| format!("Failed to open data folder: {e}"))?;
    }
    #[cfg(all(not(target_os = "macos"), not(target_os = "windows")))]
    {
        new_command("xdg-open")
            .arg(data_dir)
            .spawn()
            .map_err(|e| format!("Failed to open data folder: {e}"))?;
    }
    Ok(())
}

pub fn reclaim_disk_space(data_dir: &Path) -> Result<String, String> {
    let docker = resolve_docker_binary().ok_or_else(|| "Docker CLI not found.".to_string())?;
    if docker_info_snapshot(&docker).is_none() {
        return Err("Docker Desktop is not running.".to_string());
    }
    let settings = get_desktop_settings(data_dir);
    let mut notes = Vec::new();

    if !settings.deep_extraction && settings.deep_image_pulled {
        let out = new_command(&docker.to_string_lossy())
            .args(["rmi", "vi5ha1/acadmess-deep:latest"])
            .output();
        if let Ok(o) = out {
            if o.status.success() {
                notes.push("Removed unused vi5ha1/acadmess-deep:latest image.");
            }
        }
    }

    if !settings.slide_rendering && settings.libreoffice_image_pulled {
        let _ = new_command(&docker.to_string_lossy())
            .args(["rm", "-f", "acadmess-local-libreoffice"])
            .output();
        let out = new_command(&docker.to_string_lossy())
            .args(["rmi", "vi5ha1/acadmess-libreoffice:latest"])
            .output();
        if let Ok(o) = out {
            if o.status.success() {
                notes.push("Removed unused vi5ha1/acadmess-libreoffice:latest image.");
            }
        }
    }

    let prune = new_command(&docker.to_string_lossy())
        .args(["image", "prune", "-f"])
        .output()
        .map_err(|e| format!("Failed to prune Docker images: {e}"))?;
    let prune_out = String::from_utf8_lossy(&prune.stdout).trim().to_string();
    if !prune_out.is_empty() {
        notes.push(Box::leak(prune_out.into_boxed_str()));
    }
    if notes.is_empty() {
        Ok("No unused optional images or dangling layers to remove.".to_string())
    } else {
        Ok(notes.join("\n"))
    }
}
