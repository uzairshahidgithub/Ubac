mod commands;
mod engine;
mod tray;

use commands::LaunchConfigState;
use engine::EngineState;
use serde_json::json;
use std::env;
use tauri::{Manager, RunEvent};

fn configure_linux_environment() {
    let is_headless_env = env::var("UBAC_HEADLESS")
        .map(|v| v == "1" || v.eq_ignore_ascii_case("true"))
        .unwrap_or(false);
    let is_xvfb_display = env::var("DISPLAY")
        .map(|d| d.starts_with(":99"))
        .unwrap_or(false);

    if (is_headless_env || is_xvfb_display) && env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none()
    {
        env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
    }

    gtk::glib::set_prgname(Some("ubac"));
    gtk::glib::set_application_name("Ubac");
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    configure_linux_environment();

    let launch_state = LaunchConfigState::from_env_args();
    let should_reset_wizard = launch_state.reset_wizard;

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .manage(launch_state)
        .setup(move |app| {
            let handle = app.handle().clone();
            let engine = EngineState::start(handle.clone());
            app.manage(engine.clone());

            if should_reset_wizard {
                let engine_clone = engine.clone();
                std::thread::spawn(move || {
                    if let Err(err) = engine_clone.call(
                        "cli-reset-wizard".to_string(),
                        "onboarding.reset".to_string(),
                        json!({}),
                    ) {
                        eprintln!(
                            "[ubac-desktop] --reset-wizard failed ({}): {}",
                            err.code, err.message
                        );
                    }
                });
            }

            if let Err(err) = tray::init_tray(&handle) {
                eprintln!("[ubac-desktop] System tray unavailable: {}", err);
            }

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::ubac_rpc,
            commands::get_launch_config,
            commands::set_window_mode,
            commands::pick_font_files,
            commands::pick_folder,
            commands::pick_backup_archive,
            commands::save_backup_archive,
            commands::send_notification,
            commands::open_external_url,
        ])
        .build(tauri::generate_context!())
        .expect("error while building Ubac Tauri application");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Some(engine) = app_handle.try_state::<EngineState>() {
                engine.shutdown();
            }
        }
    });
}
