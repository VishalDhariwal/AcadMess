mod commands;
mod docker;
mod env;

use std::sync::atomic::{AtomicBool, Ordering};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WindowEvent};
use tauri_plugin_opener::OpenerExt;

static SHUTTING_DOWN: AtomicBool = AtomicBool::new(false);

fn open_url_in_os_browser(app: &AppHandle, url: &str) {
    let url_owned = url.to_string();
    let handle = app.clone();
    std::thread::spawn(move || {
        let mut opened = handle.opener().open_url(&url_owned, None::<&str>).is_ok();
        if !opened {
            #[cfg(target_os = "macos")]
            {
                opened = std::process::Command::new("open")
                    .arg(&url_owned)
                    .status()
                    .map(|s| s.success())
                    .unwrap_or(false);
            }
            #[cfg(target_os = "windows")]
            {
                opened = std::process::Command::new("rundll32")
                    .args(["url.dll,FileProtocolHandler", &url_owned])
                    .status()
                    .map(|s| s.success())
                    .unwrap_or(false);
            }
        }
        if !opened {
            if let Ok(dir) = env::app_data_dir() {
                let _ = std::fs::OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(dir.join("logs/desktop.log"))
                    .and_then(|mut f| {
                        use std::io::Write;
                        writeln!(f, "Failed to open external URL: {url_owned}")
                    });
            }
        }
    });
}

fn open_or_focus_control(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("control") {
        let _ = win.show();
        let _ = win.set_focus();
        return;
    }
    let _ = tauri::WebviewWindowBuilder::new(app, "control", WebviewUrl::App("control.html".into()))
        .title("AcadMess Controls & Logs")
        .inner_size(760.0, 560.0)
        .min_inner_size(600.0, 440.0)
        .center()
        .build();
}

fn shutdown_containers_and_exit(app: &AppHandle) {
    if SHUTTING_DOWN.swap(true, Ordering::SeqCst) {
        return;
    }
    if let Ok(dir) = env::app_data_dir() {
        let _ = docker::stop_stack(&dir);
    }
    app.exit(0);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let data_dir = env::app_data_dir().map_err(std::io::Error::other)?;
            if let Err(err) = env::sync_bundled_resources(app.handle(), &data_dir)
                .and_then(|_| env::ensure_env_local(&data_dir).map(|_| ()))
            {
                let _ = std::fs::create_dir_all(data_dir.join("logs"));
                let _ = std::fs::write(data_dir.join("logs/startup_error.log"), &err);
                return Err(Box::new(std::io::Error::other(err)));
            }

            let main_handle = app.handle().clone();
            let main_handle_nw = app.handle().clone();
            tauri::WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("AcadMess")
                .inner_size(1240.0, 840.0)
                .min_inner_size(900.0, 640.0)
                .center()
                .initialization_script(
                    r#"
                    document.addEventListener('click', (e) => {
                      const a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
                      if (!a) return;
                      try {
                        const u = new URL(a.href);
                        if ((u.protocol === 'http:' || u.protocol === 'https:') &&
                            u.hostname !== 'localhost' && u.hostname !== '127.0.0.1' && u.hostname !== 'tauri.localhost') {
                          a.removeAttribute('target');
                        }
                      } catch (_) {}
                    }, true);
                    "#,
                )
                .on_navigation(move |url| {
                    let scheme = url.scheme();
                    if scheme == "http" || scheme == "https" {
                        let host = url.host_str().unwrap_or("");
                        if host != "localhost" && host != "127.0.0.1" && host != "tauri.localhost" {
                            open_url_in_os_browser(&main_handle, url.as_str());
                            return false;
                        }
                        if url.path() == "/ui/settings" {
                            let _ = commands::open_settings_window(main_handle.clone());
                            return false;
                        }
                    }
                    true
                })
                .on_new_window(move |url, _features| {
                    let scheme = url.scheme();
                    if scheme == "http" || scheme == "https" {
                        let host = url.host_str().unwrap_or("");
                        if host != "localhost" && host != "127.0.0.1" && host != "tauri.localhost" {
                            open_url_in_os_browser(&main_handle_nw, url.as_str());
                            return tauri::webview::NewWindowResponse::Deny;
                        }
                    }
                    tauri::webview::NewWindowResponse::Allow
                })
                .build()?;

            let open_item = MenuItem::with_id(app, "open_app", "Open AcadMess", true, None::<&str>)?;
            let settings_item =
                MenuItem::with_id(app, "open_settings", "Settings…", true, None::<&str>)?;
            let ctrl_item =
                MenuItem::with_id(app, "open_ctrl", "Controls & Logs", true, None::<&str>)?;
            let start_item = MenuItem::with_id(app, "start_all", "Start Services", true, None::<&str>)?;
            let stop_item = MenuItem::with_id(app, "stop_all", "Stop Services", true, None::<&str>)?;
            let restart_item =
                MenuItem::with_id(app, "restart_all", "Restart Services", true, None::<&str>)?;
            let quit_item =
                MenuItem::with_id(app, "quit_app", "Quit AcadMess (Stops Containers)", true, None::<&str>)?;

            let menu = Menu::with_items(
                app,
                &[
                    &open_item,
                    &settings_item,
                    &ctrl_item,
                    &PredefinedMenuItem::separator(app)?,
                    &start_item,
                    &stop_item,
                    &restart_item,
                    &PredefinedMenuItem::separator(app)?,
                    &quit_item,
                ],
            )?;

            let mut tray_builder = TrayIconBuilder::new()
                .menu(&menu)
                .tooltip("AcadMess Desktop")
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open_app" => {
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.show();
                            let _ = win.set_focus();
                        }
                    }
                    "open_settings" => {
                        let _ = commands::open_settings_window(app.clone());
                    }
                    "open_ctrl" => open_or_focus_control(app),
                    "start_all" => {
                        std::thread::spawn(|| {
                            if let Ok(dir) = env::app_data_dir() {
                                let _ = docker::sync_postgres_and_start(&dir);
                            }
                        });
                    }
                    "stop_all" => {
                        std::thread::spawn(|| {
                            if let Ok(dir) = env::app_data_dir() {
                                let _ = docker::stop_stack(&dir);
                            }
                        });
                    }
                    "restart_all" => {
                        std::thread::spawn(|| {
                            if let Ok(dir) = env::app_data_dir() {
                                let _ = docker::restart_stack(&dir);
                            }
                        });
                    }
                    "quit_app" => {
                        let handle = app.clone();
                        std::thread::spawn(move || shutdown_containers_and_exit(&handle));
                    }
                    _ => {}
                });

            if let Some(icon) = app.default_window_icon().cloned() {
                tray_builder = tray_builder.icon(icon);
            }
            tray_builder.build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if window.label() == "main" {
                    api.prevent_close();
                    let _ = window.hide();
                    let handle = window.app_handle().clone();
                    std::thread::spawn(move || shutdown_containers_and_exit(&handle));
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_status,
            commands::start_docker_desktop,
            commands::start_services,
            commands::stop_services,
            commands::restart_services,
            commands::reset_database_volume,
            commands::get_service_logs,
            commands::enable_cloudflare_tunnel,
            commands::disable_tunnels,
            commands::open_web_app,
            commands::open_control_window,
            commands::open_settings_window,
            commands::open_external_url,
            commands::get_settings,
            commands::toggle_deep_extraction,
            commands::toggle_slide_rendering,
            commands::toggle_reranker,
            commands::update_workers_mode,
            commands::open_app_data_folder,
            commands::reclaim_space,
        ])
        .build(tauri::generate_context!())
        .expect("error while building AcadMess Desktop");

    app.run(|app_handle, event| {
        if let RunEvent::ExitRequested { api, .. } = event {
            if !SHUTTING_DOWN.load(Ordering::SeqCst) {
                api.prevent_exit();
                let handle = app_handle.clone();
                std::thread::spawn(move || shutdown_containers_and_exit(&handle));
            }
        }
    });
}
