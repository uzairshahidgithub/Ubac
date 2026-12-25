use crate::engine::EngineState;
use serde_json::{json, Value};
use std::sync::atomic::{AtomicU64, Ordering};
use std::thread;
use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager};

static TRAY_RPC_SEQ: AtomicU64 = AtomicU64::new(1);

fn show_main_window(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("main") {
        let _ = win.unminimize();
        let _ = win.show();
        let _ = win.set_focus();
    }
}

fn dispatch_tray_rpc(app: AppHandle, method: &'static str, params: Value, action_label: &'static str) {
    let seq = TRAY_RPC_SEQ.fetch_add(1, Ordering::Relaxed);
    let req_id = format!("tray-{}-{}", action_label, seq);
    thread::spawn(move || {
        let engine = app.state::<EngineState>().inner().clone();
        match engine.call(req_id, method.to_string(), params) {
            Ok(_) => {
                let _ = app.emit(
                    "ubac://tray-action",
                    json!({ "action": action_label, "ok": true }),
                );
            }
            Err(err) => {
                eprintln!(
                    "[ubac-desktop] Tray action '{}' failed ({}): {}",
                    action_label, err.code, err.message
                );
                let _ = app.emit(
                    "ubac://tray-action",
                    json!({ "action": action_label, "ok": false, "error": err }),
                );
            }
        }
    });
}

pub fn init_tray(app: &AppHandle) -> tauri::Result<()> {
    let open_item = MenuItem::with_id(app, "open", "Open Ubac", true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;
    let light_item = MenuItem::with_id(app, "light", "Light Mode", true, None::<&str>)?;
    let dark_item = MenuItem::with_id(app, "dark", "Dark Mode", true, None::<&str>)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let balanced_item = MenuItem::with_id(app, "balanced", "Balanced Speed", true, None::<&str>)?;
    let max_speed_item =
        MenuItem::with_id(app, "performance", "Maximum Speed", true, None::<&str>)?;
    let sep3 = PredefinedMenuItem::separator(app)?;
    let quit_item = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;

    let menu = Menu::with_items(
        app,
        &[
            &open_item,
            &sep1,
            &light_item,
            &dark_item,
            &sep2,
            &balanced_item,
            &max_speed_item,
            &sep3,
            &quit_item,
        ],
    )?;

    let mut builder = TrayIconBuilder::with_id("ubac-tray")
        .menu(&menu)
        .tooltip("Ubac")
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "open" => show_main_window(app),
            "light" => dispatch_tray_rpc(
                app.clone(),
                "appearance.setColorScheme",
                json!({ "scheme": "prefer-light" }),
                "light",
            ),
            "dark" => dispatch_tray_rpc(
                app.clone(),
                "appearance.setColorScheme",
                json!({ "scheme": "prefer-dark" }),
                "dark",
            ),
            "balanced" => dispatch_tray_rpc(
                app.clone(),
                "performance.applyProfile",
                json!({ "profile": "balanced" }),
                "balanced",
            ),
            "performance" => dispatch_tray_rpc(
                app.clone(),
                "performance.applyProfile",
                json!({ "profile": "performance" }),
                "performance",
            ),
            "quit" => {
                app.state::<EngineState>().shutdown();
                app.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main_window(tray.app_handle());
            }
        });

    if let Ok(icon) = Image::from_bytes(include_bytes!("../icons/32x32.png")) {
        builder = builder.icon(icon);
    } else if let Some(icon) = app.default_window_icon().cloned() {
        builder = builder.icon(icon);
    }

    let _tray = builder.build(app)?;
    Ok(())
}
