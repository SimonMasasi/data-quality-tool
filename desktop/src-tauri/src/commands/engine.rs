//! Commands the UI uses to find and control the engine sidecar.

use tauri::{AppHandle, State};

use crate::error::Result;
use crate::sidecar::{EngineManager, EngineStatus};

/// The engine's current state; when ready it carries the base URL and token.
#[tauri::command]
pub fn get_engine_status(engine: State<'_, EngineManager>) -> EngineStatus {
    engine.status()
}

/// Stop the engine (if running) and start a fresh one. Used by the UI's
/// "Restart engine" button after a failure.
#[tauri::command]
pub fn restart_engine(app: AppHandle, engine: State<'_, EngineManager>) -> Result<()> {
    engine.restart(&app);
    Ok(())
}
