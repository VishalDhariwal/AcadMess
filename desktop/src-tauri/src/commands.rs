use crate::docker::{
    fetch_logs, get_desktop_settings, get_system_status, launch_docker_desktop, open_data_folder,
    reclaim_disk_space, reset_database, restart_stack, set_deep_extraction, set_reranker_enabled,
    set_slide_rendering, set_workers_mode, start_cloudflare_tunnel, stop_stack, stop_tunnels,
    sync_postgres_and_start, DesktopSettings, SystemStatus,
};
use crate::env::app_data_dir;
use tauri::{AppHandle, Manager, WebviewUrl};
use tauri_plugin_opener::OpenerExt;

#[tauri::command]
pub fn open_external_url(app: AppHandle, url: String) -> Result<(), String> {
    if !url.starts_with("http://") && !url.starts_with("https://") {
        return Err("Only http/https URLs are allowed.".to_string());
    }
    app.opener()
        .open_url(&url, None::<&str>)
        .map_err(|e| format!("Failed to open browser: {e}"))
}

#[tauri::command]
pub async fn get_status() -> Result<SystemStatus, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        Ok(get_system_status(&dir))
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub fn start_docker_desktop() -> Result<(), String> {
    launch_docker_desktop()
}

#[tauri::command]
pub async fn start_services() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        sync_postgres_and_start(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn stop_services() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        stop_stack(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn restart_services() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        restart_stack(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn reset_database_volume() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        reset_database(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn get_service_logs(service: String, tail: Option<u32>) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = app_data_dir()?;
        fetch_logs(&dir, &service, tail.unwrap_or(200))
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn enable_cloudflare_tunnel() -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        start_cloudflare_tunnel(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn disable_tunnels() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        stop_tunnels(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub fn open_web_app(app: AppHandle) -> Result<(), String> {
    if let Some(win) = app.get_webview_window("main") {
        let url: tauri::Url = "http://localhost:8000/app"
            .parse()
            .map_err(|e| format!("Invalid URL: {e}"))?;
        let _ = win.navigate(url);
        let _ = win.show();
        let _ = win.set_focus();
    }
    Ok(())
}

#[tauri::command]
pub fn open_control_window(app: AppHandle) -> Result<(), String> {
    if let Some(win) = app.get_webview_window("control") {
        let _ = win.show();
        let _ = win.set_focus();
        return Ok(());
    }
    tauri::WebviewWindowBuilder::new(&app, "control", WebviewUrl::App("control.html".into()))
        .title("AcadMess Controls & Logs")
        .inner_size(760.0, 560.0)
        .min_inner_size(600.0, 440.0)
        .center()
        .build()
        .map_err(|e| format!("Failed to open control window: {e}"))?;
    Ok(())
}

#[tauri::command]
pub fn open_settings_window(app: AppHandle) -> Result<(), String> {
    if let Some(win) = app.get_webview_window("settings") {
        let _ = win.show();
        let _ = win.set_focus();
        return Ok(());
    }
    tauri::WebviewWindowBuilder::new(&app, "settings", WebviewUrl::App("settings.html".into()))
        .title("AcadMess Settings")
        .inner_size(720.0, 680.0)
        .min_inner_size(580.0, 520.0)
        .center()
        .build()
        .map_err(|e| format!("Failed to open settings window: {e}"))?;
    Ok(())
}

#[tauri::command]
pub async fn get_settings() -> Result<DesktopSettings, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        Ok(get_desktop_settings(&dir))
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn toggle_deep_extraction(enabled: bool) -> Result<DesktopSettings, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = app_data_dir()?;
        set_deep_extraction(&dir, enabled)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn toggle_slide_rendering(enabled: bool) -> Result<DesktopSettings, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = app_data_dir()?;
        set_slide_rendering(&dir, enabled)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn toggle_reranker(enabled: bool) -> Result<DesktopSettings, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = app_data_dir()?;
        set_reranker_enabled(&dir, enabled)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn update_workers_mode(mode: String) -> Result<DesktopSettings, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = app_data_dir()?;
        set_workers_mode(&dir, &mode)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub fn open_app_data_folder() -> Result<(), String> {
    let dir = app_data_dir()?;
    open_data_folder(&dir)
}

#[tauri::command]
pub async fn reclaim_space() -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let dir = app_data_dir()?;
        reclaim_disk_space(&dir)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}
