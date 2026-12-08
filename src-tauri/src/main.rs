#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{Emitter, Manager, RunEvent, State, WindowEvent};
use tauri_plugin_notification::NotificationExt;

#[cfg(windows)]
use std::os::windows::process::CommandExt;
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

const APP_DIR_NAME: &str = "AgentBridgeMonitor";

#[derive(Debug, Clone, Deserialize)]
struct ServerInfo {
    url: String,
    pid: u32,
    #[serde(default)]
    token: String,
    #[serde(default)]
    owner: String,
    #[serde(default)]
    version: String,
}

#[derive(Debug, Clone)]
struct Ready {
    url: String,
    token: String,
    owned: bool,
    mode: String,
}

#[derive(Default)]
struct BackendInner {
    ready: Option<Ready>,
    error: Option<String>,
}

struct Backend {
    inner: Mutex<BackendInner>,
    child: Mutex<Option<Child>>,
}

struct Flags {
    close_to_tray: AtomicBool,
    notifications: AtomicBool,
}

#[derive(Serialize)]
struct BackendInfo {
    ready: bool,
    url: Option<String>,
    token: Option<String>,
    owned: Option<bool>,
    mode: Option<String>,
    error: Option<String>,
    app_version: String,
}

fn app_data_dir() -> PathBuf {
    let base = std::env::var("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(std::env::var("USERPROFILE").unwrap_or_default()));
    base.join(APP_DIR_NAME)
}

fn server_json_path() -> PathBuf {
    app_data_dir().join("cache").join("server.json")
}

fn log_path() -> PathBuf {
    let dir = app_data_dir().join("logs");
    let _ = std::fs::create_dir_all(&dir);
    dir.join("backend.log")
}

fn read_server_info() -> Option<ServerInfo> {
    let raw = std::fs::read_to_string(server_json_path()).ok()?;
    serde_json::from_str::<ServerInfo>(&raw).ok()
}

fn health_ok(base: &str, token: &str, timeout: Duration) -> bool {
    let authority = base
        .trim_start_matches("http://")
        .trim_start_matches("https://")
        .trim_end_matches('/');
    let authority = authority.split('/').next().unwrap_or("");
    let addr: SocketAddr = match authority.parse() {
        Ok(a) => a,
        Err(_) => return false,
    };
    let mut stream = match TcpStream::connect_timeout(&addr, timeout) {
        Ok(s) => s,
        Err(_) => return false,
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let request = format!(
        "GET /api/health HTTP/1.1\r\nHost: {}\r\nX-Monitor-Token: {}\r\nConnection: close\r\n\r\n",
        authority, token
    );
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 64];
    match stream.read(&mut buf) {
        Ok(n) => {
            let head = String::from_utf8_lossy(&buf[..n]);
            head.starts_with("HTTP/1.1 200") || head.starts_with("HTTP/1.0 200")
        }
        Err(_) => false,
    }
}

fn sidecar_path(app: &tauri::AppHandle) -> Option<PathBuf> {
    let resource = app.path().resource_dir().ok()?;
    let candidate = resource
        .join("binaries")
        .join("agentbridge-backend")
        .join("agentbridge-backend.exe");
    if candidate.exists() {
        Some(candidate)
    } else {
        None
    }
}

fn dev_backend() -> Option<(PathBuf, PathBuf)> {
    // Development fallback: run the Python package from the repository.
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let backend = root.join("backend");
    let server = backend.join("agentbridge_monitor").join("server.py");
    if !server.exists() {
        return None;
    }
    for python in [r"E:\Anaconda\python.exe", r"C:\Python312\python.exe"] {
        let p = PathBuf::from(python);
        if p.exists() {
            return Some((p, backend));
        }
    }
    if let Ok(where_out) = Command::new("where").arg("python").output() {
        let text = String::from_utf8_lossy(&where_out.stdout);
        if let Some(first) = text.lines().next() {
            let p = PathBuf::from(first.trim());
            if p.exists() {
                return Some((p, backend));
            }
        }
    }
    None
}

fn attach_existing() -> Option<Ready> {
    let info = read_server_info()?;
    if info.token.is_empty() {
        return None;
    }
    if health_ok(&info.url, &info.token, Duration::from_millis(2500)) {
        return Some(Ready {
            url: info.url,
            token: info.token,
            owned: false,
            mode: if info.owner == "desktop" {
                "attached-desktop".to_string()
            } else {
                "attached-existing".to_string()
            },
        });
    }
    None
}

fn spawn_backend(app: &tauri::AppHandle, token: &str) -> Result<(Child, String), String> {
    let log = log_path();
    let mut command;
    if let Some(sidecar) = sidecar_path(app) {
        command = Command::new(sidecar);
        command
            .arg("--port")
            .arg("0")
            .arg("--token")
            .arg(token)
            .arg("--owner")
            .arg("desktop")
            .arg("--log")
            .arg(&log);
    } else if let Some((python, backend)) = dev_backend() {
        command = Command::new(python);
        command
            .arg("-X")
            .arg("utf8")
            .arg("-m")
            .arg("agentbridge_monitor.server")
            .arg("--port")
            .arg("0")
            .arg("--token")
            .arg(token)
            .arg("--owner")
            .arg("desktop")
            .arg("--log")
            .arg(&log)
            .current_dir(&backend)
            .env("PYTHONPATH", &backend);
    } else {
        return Err("安装包缺少后端组件，且未找到可用的本地 Python。请重新安装 AgentBridge Monitor。".to_string());
    }
    command
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        command.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = command.spawn().map_err(|e| format!("无法启动本地数据服务：{e}"))?;
    let pid = child.id();
    let deadline = Instant::now() + Duration::from_secs(90);
    while Instant::now() < deadline {
        if let Some(info) = read_server_info() {
            if info.pid == pid && health_ok(&info.url, token, Duration::from_millis(1200)) {
                return Ok((child, info.url));
            }
        }
        thread::sleep(Duration::from_millis(400));
    }
    let _ = child.kill();
    Err("本地数据服务在 90 秒内未就绪，详见日志目录。".to_string())
}

fn initialise_backend(handle: tauri::AppHandle) {
    let backend = handle.state::<Backend>();
    let token = uuid::Uuid::new_v4().simple().to_string();

    let result: Result<Ready, String> = match attach_existing() {
        Some(ready) => Ok(ready),
        None => match spawn_backend(&handle, &token) {
            Ok((child, url)) => {
                *backend.child.lock().unwrap() = Some(child);
                Ok(Ready {
                    url,
                    token,
                    owned: true,
                    mode: "spawned".to_string(),
                })
            }
            Err(err) => Err(err),
        },
    };

    let mut guard = backend.inner.lock().unwrap();
    match result {
        Ok(ready) => guard.ready = Some(ready),
        Err(err) => guard.error = Some(err),
    }
}

#[tauri::command]
fn backend_info(state: State<'_, Backend>) -> BackendInfo {
    let guard = state.inner.lock().unwrap();
    BackendInfo {
        ready: guard.ready.is_some(),
        url: guard.ready.as_ref().map(|r| r.url.clone()),
        token: guard.ready.as_ref().map(|r| r.token.clone()),
        owned: guard.ready.as_ref().map(|r| r.owned),
        mode: guard.ready.as_ref().map(|r| r.mode.clone()),
        error: guard.error.clone(),
        app_version: env!("CARGO_PKG_VERSION").to_string(),
    }
}

#[tauri::command]
fn set_close_behavior(flags: State<'_, Flags>, to_tray: bool) {
    flags.close_to_tray.store(to_tray, Ordering::Relaxed);
}

#[tauri::command]
fn set_notifications_enabled(flags: State<'_, Flags>, enabled: bool) {
    flags.notifications.store(enabled, Ordering::Relaxed);
}

#[tauri::command]
fn notify_task(app: tauri::AppHandle, flags: State<'_, Flags>, title: String, body: String) {
    if !flags.notifications.load(Ordering::Relaxed) {
        return;
    }
    let _ = app
        .notification()
        .builder()
        .title(title)
        .body(body)
        .show();
}

#[tauri::command]
async fn save_export(suggested_name: String, content: String) -> Result<Option<String>, String> {
    let name = suggested_name.clone();
    let payload = content.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let file = rfd::FileDialog::new().set_file_name(&name).save_file();
        if let Some(path) = file {
            std::fs::write(&path, payload).map_err(|e| e.to_string())?;
            Ok(Some(path.display().to_string()))
        } else {
            Ok(None)
        }
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
fn quit_app(app: tauri::AppHandle) {
    if let Some(backend) = app.try_state::<Backend>() {
        shutdown_backend(&backend);
    }
    app.exit(0);
}

#[tauri::command]
fn open_config_dir() -> Result<(), String> {
    let dir = app_data_dir();
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    #[cfg(windows)]
    {
        Command::new("explorer")
            .arg(&dir)
            .spawn()
            .map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn shutdown_backend(backend: &Backend) {
    let mut slot = backend.child.lock().unwrap();
    if let Some(mut child) = slot.take() {
        let pid = child.id();
        let _ = child.kill();
        let _ = child.wait();
        if let Some(info) = read_server_info() {
            if info.pid == pid {
                let _ = std::fs::remove_file(server_json_path());
            }
        }
    }
}

fn show_main(app: &tauri::AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            show_main(app);
        }))
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_notification::init())
        .manage(Backend {
            inner: Mutex::new(BackendInner::default()),
            child: Mutex::new(None),
        })
        .manage(Flags {
            close_to_tray: AtomicBool::new(true),
            notifications: AtomicBool::new(true),
        })
        .invoke_handler(tauri::generate_handler![
            backend_info,
            set_close_behavior,
            set_notifications_enabled,
            notify_task,
            save_export,
            open_config_dir,
            quit_app
        ])
        .setup(|app| {
            let handle = app.app_handle().clone();
            let menu_handle = handle.clone();
            let open = MenuItem::with_id(app, "open", "打开主窗口 / Open", true, None::<&str>)?;
            let settings = MenuItem::with_id(app, "settings", "设置 / Settings", true, None::<&str>)?;
            let notifications =
                CheckMenuItem::with_id(app, "notifications", "系统通知 / Notifications", true, true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "退出 / Quit", true, None::<&str>)?;
            let menu = Menu::with_items(
                app,
                &[&open, &settings, &notifications, &PredefinedMenuItem::separator(app)?, &quit],
            )?;
            let tray = TrayIconBuilder::with_id("main-tray")
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("AgentBridge Monitor")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "open" => show_main(app),
                    "settings" => {
                        show_main(app);
                        let _ = app.emit("open-settings", ());
                    }
                    "notifications" => {
                        let flags = app.state::<Flags>();
                        let next = !flags.notifications.load(Ordering::Relaxed);
                        flags.notifications.store(next, Ordering::Relaxed);
                    }
                    "quit" => {
                        if let Some(backend) = app.try_state::<Backend>() {
                            shutdown_backend(&backend);
                        }
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(move |_tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        show_main(&menu_handle);
                    }
                })
                .build(app)?;

            // keep the tray handle alive for the lifetime of the app
            app.manage(tray);
            thread::spawn(move || initialise_backend(handle));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building AgentBridge Monitor")
        .run(|app, event| match event {
            RunEvent::WindowEvent {
                label,
                event: WindowEvent::CloseRequested { api, .. },
                ..
            } if label == "main" => {
                let flags = app.state::<Flags>();
                if flags.close_to_tray.load(Ordering::Relaxed) {
                    api.prevent_close();
                    if let Some(window) = app.get_webview_window("main") {
                        let _ = window.hide();
                    }
                } else if let Some(backend) = app.try_state::<Backend>() {
                    shutdown_backend(&backend);
                }
            }
            RunEvent::Exit => {
                if let Some(backend) = app.try_state::<Backend>() {
                    shutdown_backend(&backend);
                }
            }
            _ => {}
        });
}
