use crate::engine::{EngineState, RpcError};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use tauri::{AppHandle, LogicalSize, State, WebviewWindow};
use tauri_plugin_dialog::{DialogExt, FilePath};
use tauri_plugin_notification::NotificationExt;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LaunchConfig {
    pub view: String,
    pub args: Vec<String>,
}

#[derive(Debug, Clone)]
pub struct LaunchConfigState {
    pub config: LaunchConfig,
    pub reset_wizard: bool,
}

impl LaunchConfigState {
    pub fn from_env_args() -> Self {
        let raw_args: Vec<String> = std::env::args().skip(1).collect();
        let mut view = "auto".to_string();
        let mut reset_wizard = false;

        for arg in &raw_args {
            match arg.as_str() {
                "--wizard" => view = "wizard".to_string(),
                "--get-started" => view = "get_started".to_string(),
                "--storybook" => view = "storybook".to_string(),
                "--dashboard" => view = "dashboard".to_string(),
                "--reset-wizard" => {
                    reset_wizard = true;
                    view = "wizard".to_string();
                }
                other if other.starts_with("ubac://") => {
                    let route = other
                        .trim_start_matches("ubac://")
                        .trim_matches('/')
                        .split('?')
                        .next()
                        .unwrap_or("")
                        .to_ascii_lowercase();
                    match route.as_str() {
                        "wizard" | "setup" => view = "wizard".to_string(),
                        "get-started" | "get_started" | "welcome" => {
                            view = "get_started".to_string()
                        }
                        "storybook" => view = "storybook".to_string(),
                        "dashboard" | "appearance" | "typography" | "extensions"
                        | "performance" | "backups" | "about" => {
                            view = "dashboard".to_string();
                        }
                        _ => {}
                    }
                }
                _ => {}
            }
        }

        Self {
            config: LaunchConfig {
                view,
                args: raw_args,
            },
            reset_wizard,
        }
    }
}

fn file_path_to_string(fp: FilePath) -> Option<String> {
    match fp.into_path() {
        Ok(p) => Some(p.to_string_lossy().to_string()),
        Err(_) => None,
    }
}

#[tauri::command]
pub async fn ubac_rpc(
    id: String,
    method: String,
    params: Option<Value>,
    state: State<'_, EngineState>,
) -> Result<Value, RpcError> {
    let engine = state.inner().clone();
    let payload = params.unwrap_or_else(|| Value::Object(serde_json::Map::new()));
    tauri::async_runtime::spawn_blocking(move || engine.call(id, method, payload))
        .await
        .map_err(|err| RpcError::new("UBAC-IPC-TASK", format!("RPC task join error: {}", err)))?
}

#[tauri::command]
pub fn get_launch_config(state: State<'_, LaunchConfigState>) -> LaunchConfig {
    state.config.clone()
}

#[tauri::command]
pub fn set_window_mode(window: WebviewWindow, mode: String) -> Result<(), String> {
    match mode.as_str() {
        "popup" => {
            window
                .set_resizable(false)
                .map_err(|e| e.to_string())?;
            window
                .set_min_size(Some(LogicalSize::new(640.0, 500.0)))
                .map_err(|e| e.to_string())?;
            window
                .set_size(LogicalSize::new(680.0, 540.0))
                .map_err(|e| e.to_string())?;
            window.center().map_err(|e| e.to_string())?;
        }
        "dashboard" => {
            window
                .set_resizable(true)
                .map_err(|e| e.to_string())?;
            window
                .set_min_size(Some(LogicalSize::new(760.0, 540.0)))
                .map_err(|e| e.to_string())?;
            window
                .set_size(LogicalSize::new(1080.0, 720.0))
                .map_err(|e| e.to_string())?;
            window.center().map_err(|e| e.to_string())?;
        }
        other => {
            return Err(format!("Unsupported window mode: {}", other));
        }
    }
    Ok(())
}

#[tauri::command]
pub async fn pick_font_files(app: AppHandle) -> Result<Option<Vec<String>>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let picked = app
            .dialog()
            .file()
            .set_title("Import Custom Fonts")
            .add_filter(
                "Font Files",
                &["ttf", "otf", "ttc", "otc", "woff", "woff2"],
            )
            .blocking_pick_files();
        picked.map(|files| files.into_iter().filter_map(file_path_to_string).collect())
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn pick_folder(app: AppHandle, title: Option<String>) -> Result<Option<String>, String> {
    let dialog_title = title.unwrap_or_else(|| "Choose Folder".to_string());
    tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_title(&dialog_title)
            .blocking_pick_folder()
            .and_then(file_path_to_string)
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn pick_backup_archive(app: AppHandle) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_title("Import Ubac Backup Archive")
            .add_filter(
                "Ubac Backup Archives",
                &["ubac-backup", "zst", "gz", "tgz", "tar"],
            )
            .blocking_pick_file()
            .and_then(file_path_to_string)
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn save_backup_archive(
    app: AppHandle,
    default_name: Option<String>,
) -> Result<Option<String>, String> {
    let filename = default_name.unwrap_or_else(|| "ubac-backup.tar.zst".to_string());
    tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_title("Export Ubac Backup Archive")
            .set_file_name(&filename)
            .add_filter(
                "Ubac Backup Archives",
                &["zst", "gz", "tgz", "tar", "ubac-backup"],
            )
            .blocking_save_file()
            .and_then(file_path_to_string)
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub fn send_notification(app: AppHandle, title: String, body: String) -> Result<(), String> {
    app.notification()
        .builder()
        .title(title)
        .body(body)
        .show()
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub fn open_external_url(url: String) -> Result<(), String> {
    let trimmed = url.trim();
    if !(trimmed.starts_with("https://")
        || trimmed.starts_with("http://")
        || trimmed.starts_with("mailto:"))
    {
        return Err("Unsupported URL scheme".to_string());
    }
    std::process::Command::new("xdg-open")
        .arg(trimmed)
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("Failed to open link: {}", e))
}
