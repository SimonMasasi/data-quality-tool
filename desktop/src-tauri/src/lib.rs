//! Application entrypoint. `main.rs` is a thin shim that calls [`run`].
//!
//! The shell is deliberately thin: it starts and supervises the Python engine
//! sidecar (see [`sidecar`]) and hands its address and token to the webview.
//! All domain logic lives in the engine.

mod commands;
mod error;
mod sidecar;

use tauri::{Manager, RunEvent};

use crate::sidecar::EngineManager;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // Must be registered first: a second launch focuses the existing window
        // instead of starting a second engine.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .manage(EngineManager::default())
        .setup(|app| {
            app.state::<EngineManager>().start(app.handle());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::engine::get_engine_status,
            commands::engine::restart_engine,
        ])
        .build(tauri::generate_context!())
        .expect("error while building the Tauri application")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<EngineManager>().shutdown();
            }
        });
}
