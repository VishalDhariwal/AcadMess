use rand::RngCore;
use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use tauri::{AppHandle, Manager};

pub fn app_data_dir() -> Result<PathBuf, String> {
    let base = dirs::data_local_dir()
        .ok_or_else(|| "Could not resolve local application data directory.".to_string())?;
    Ok(base.join("AcadMess"))
}

pub fn generate_hex_secret() -> String {
    loop {
        let mut bytes = [0u8; 32];
        rand::thread_rng().fill_bytes(&mut bytes);
        let hex_str = hex::encode(bytes);
        let unique: HashSet<char> = hex_str.chars().collect();
        if unique.len() >= 12 {
            return hex_str;
        }
    }
}

fn current_uid_gid() -> (String, String) {
    #[cfg(unix)]
    {
        let uid = std::process::Command::new("id")
            .arg("-u")
            .output()
            .ok()
            .and_then(|o| String::from_utf8(o.stdout).ok())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "10001".to_string());
        let gid = std::process::Command::new("id")
            .arg("-g")
            .output()
            .ok()
            .and_then(|o| String::from_utf8(o.stdout).ok())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "10001".to_string());
        (uid, gid)
    }
    #[cfg(not(unix))]
    {
        ("1000".to_string(), "1000".to_string())
    }
}

pub fn sync_bundled_resources(app: &AppHandle, data_dir: &Path) -> Result<(), String> {
    fs::create_dir_all(data_dir).map_err(|e| format!("Failed to create data dir: {e}"))?;
    for sub in [
        "local-data/storage",
        "local-data/render_tmp",
        "local-data/hf_cache",
        "local-data/rapidocr_models",
        "logs",
        "docker/local",
        "docker/postgres",
    ] {
        fs::create_dir_all(data_dir.join(sub))
            .map_err(|e| format!("Failed to create {sub}: {e}"))?;
    }

    let resource_dir = app
        .path()
        .resource_dir()
        .map_err(|e| format!("Could not locate bundled resources: {e}"))?;

    let files = [
        "docker-compose.yml",
        "docker/local/nginx.conf",
        "docker/local/mcp-gateway.conf",
        "docker/postgres/init.sql",
    ];
    for rel in files {
        let src = resource_dir.join(rel);
        // In `tauri dev`, resources may live two levels up from target/debug.
        let resolved_src = if src.exists() {
            src
        } else {
            PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .join("../..")
                .join(rel)
        };
        if resolved_src.exists() {
            let dst = data_dir.join(rel);
            let same_path = resolved_src == dst
                || (fs::canonicalize(&resolved_src).ok().is_some()
                    && fs::canonicalize(&resolved_src).ok() == fs::canonicalize(&dst).ok());
            if !same_path {
                if let Some(parent) = dst.parent() {
                    fs::create_dir_all(parent)
                        .map_err(|e| format!("Failed to create dir for {rel}: {e}"))?;
                }
                fs::copy(&resolved_src, &dst)
                    .map_err(|e| format!("Failed to copy {rel} to app data dir: {e}"))?;
            }
        }
    }
    Ok(())
}

pub fn ensure_env_local(data_dir: &Path) -> Result<PathBuf, String> {
    let env_path = data_dir.join(".env.local");
    let (uid, gid) = current_uid_gid();

    if !env_path.exists() {
        let db_pass = generate_hex_secret();
        let sess_secret = generate_hex_secret();
        let content = format!(
            "POSTGRES_USER=acadmess\n\
             POSTGRES_PASSWORD={db_pass}\n\
             POSTGRES_DB=acadmess\n\
             ACADMESS_DEPLOYMENT_MODE=local\n\
             ACADMESS_ENV_MODE=dev\n\
             ACADMESS_DEV_OWNER_MODE=false\n\
             ACADMESS_STDIO_OWNER_MODE=false\n\
             ACADMESS_ALLOW_SELF_SCOPE=false\n\
             ACADMESS_VISION_PROVIDER=noop\n\
             ACADMESS_STORAGE_BACKEND=local\n\
             ACADMESS_INGESTION_MODE=external\n\
             ACADMESS_EMBEDDING_MODEL=BAAI/bge-base-en-v1.5\n\
             ACADMESS_EMBEDDING_DEVICE=auto\n\
             ACADMESS_RERANKER_ENABLED=false\n\
             ACADMESS_LIBREOFFICE_MODE=docker\n\
             ACADMESS_DEEP_ENABLED=false\n\
             ACADMESS_RENDER_ENABLED=false\n\
             ACADMESS_SESSION_SECRET={sess_secret}\n\
             ACADMESS_PUBLIC_BASE_URL=http://localhost:8000\n\
             ACADMESS_HOST_PORT=8000\n\
             ACADMESS_GATEWAY_PORT=8001\n\
             ACADMESS_UID={uid}\n\
             ACADMESS_GID={gid}\n\
             ACADMESS_STORAGE_ROOT=/app/data/storage\n\
             ACADMESS_RENDER_TMP_DIR=/app/data/render_tmp\n"
        );
        fs::write(&env_path, content).map_err(|e| format!("Failed to write .env.local: {e}"))?;
        return Ok(env_path);
    }

    // Ensure existing .env.local has valid 64-char hex secrets with >=12 unique chars.
    let raw = fs::read_to_string(&env_path).map_err(|e| format!("Failed to read .env.local: {e}"))?;
    let mut lines: Vec<String> = raw
        .replace("\r\n", "\n")
        .lines()
        .map(|s| s.to_string())
        .collect();
    let mut changed = false;

    for key in ["POSTGRES_PASSWORD", "ACADMESS_SESSION_SECRET"] {
        let prefix = format!("{key}=");
        let idx = lines.iter().position(|l| l.trim_start().starts_with(&prefix));
        let needs_regen = match idx {
            None => true,
            Some(i) => {
                let val = lines[i].trim_start()[prefix.len()..].trim();
                let uniq: HashSet<char> = val.chars().collect();
                val.len() != 64 || !val.chars().all(|c| c.is_ascii_hexdigit()) || uniq.len() < 12
            }
        };
        if needs_regen {
            let new_line = format!("{key}={}", generate_hex_secret());
            if let Some(i) = idx {
                lines[i] = new_line;
            } else {
                lines.push(new_line);
            }
            changed = true;
        }
    }

    if changed {
        let mut out = lines.join("\n");
        out.push('\n');
        fs::write(&env_path, out).map_err(|e| format!("Failed to update .env.local: {e}"))?;
    }
    Ok(env_path)
}

pub fn read_env_value(data_dir: &Path, key: &str) -> Option<String> {
    let env_path = data_dir.join(".env.local");
    let raw = fs::read_to_string(env_path).ok()?;
    let prefix = format!("{key}=");
    for line in raw.replace("\r\n", "\n").lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        if let Some(rest) = trimmed.strip_prefix(&prefix) {
            let val = rest.trim().trim_matches('"').trim_matches('\'');
            if !val.is_empty() {
                return Some(val.to_string());
            }
        }
    }
    None
}

pub fn set_env_value(data_dir: &Path, key: &str, value: Option<&str>) -> Result<(), String> {
    ensure_env_local(data_dir)?;
    let env_path = data_dir.join(".env.local");
    let raw = fs::read_to_string(&env_path).map_err(|e| format!("Failed to read .env.local: {e}"))?;
    let prefix = format!("{key}=");
    let mut lines: Vec<String> = raw
        .replace("\r\n", "\n")
        .lines()
        .filter(|l| !l.trim_start().starts_with(&prefix))
        .map(|s| s.to_string())
        .collect();
    if let Some(val) = value {
        lines.push(format!("{key}={val}"));
    }
    let mut out = lines.join("\n");
    out.push('\n');
    fs::write(&env_path, out).map_err(|e| format!("Failed to write .env.local: {e}"))?;
    Ok(())
}
