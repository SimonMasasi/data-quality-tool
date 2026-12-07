//! Lifecycle of the Python engine sidecar.
//!
//! The shell owns the engine process:
//! 1. **Start**: spawn the engine with a fresh per-launch bearer token and the
//!    app data dir in its environment, and a pipe on its stdin.
//! 2. **Handshake**: the engine binds 127.0.0.1 on an OS-assigned port and
//!    prints `DQ_ENGINE_READY {"port":…,"pid":…,"version":…}` on stdout. The
//!    shell parses that line and publishes [`EngineStatus::Ready`] to the UI.
//! 3. **Supervise**: if the engine exits unexpectedly it is restarted, up to
//!    [`MAX_ATTEMPTS`] times, then reported as [`EngineStatus::Failed`].
//! 4. **Stop**: closing the engine's stdin tells it to exit (it watches for
//!    EOF). If the shell itself crashes, the OS closes that pipe, so the engine
//!    never outlives the app.
//!
//! Every start bumps a generation counter. Threads that belong to an older
//! generation notice and stop touching shared state, so a restart can never be
//! confused by output or exit events from the process it replaced.

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard};
use std::thread;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager};

use crate::error::{Error, Result};

/// Event the UI listens to for status changes.
pub const STATUS_EVENT: &str = "engine-status";
const READY_PREFIX: &str = "DQ_ENGINE_READY ";
/// Starts in a row (initial + automatic restarts) before giving up.
const MAX_ATTEMPTS: u32 = 3;
/// Generous: the very first launch compiles bytecode for the data libraries.
const STARTUP_TIMEOUT: Duration = Duration::from_secs(120);
const SHUTDOWN_GRACE: Duration = Duration::from_secs(5);
const POLL_INTERVAL: Duration = Duration::from_millis(250);

#[derive(Debug, Clone, Serialize)]
#[serde(tag = "state", rename_all = "camelCase", rename_all_fields = "camelCase")]
pub enum EngineStatus {
    Starting {
        attempt: u32,
    },
    Ready {
        base_url: String,
        token: String,
        version: String,
        pid: u32,
    },
    Failed {
        message: String,
    },
}

#[derive(Deserialize)]
struct ReadyLine {
    port: u16,
    pid: u32,
    version: String,
}

struct Running {
    child: Child,
    /// Held open for the engine's lifetime; dropping it asks the engine to exit.
    stdin: Option<ChildStdin>,
}

#[derive(Default)]
struct Inner {
    status: Mutex<Option<EngineStatus>>,
    running: Mutex<Option<Running>>,
    generation: AtomicU64,
    shutting_down: AtomicBool,
}

#[derive(Default, Clone)]
pub struct EngineManager {
    inner: Arc<Inner>,
}

fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
    m.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

impl EngineManager {
    pub fn status(&self) -> EngineStatus {
        lock(&self.inner.status)
            .clone()
            .unwrap_or(EngineStatus::Starting { attempt: 1 })
    }

    pub fn start(&self, app: &AppHandle) {
        self.start_attempt(app, 1);
    }

    /// Stop the current engine (if any) and start a fresh one.
    pub fn restart(&self, app: &AppHandle) {
        self.stop();
        self.inner.shutting_down.store(false, Ordering::SeqCst);
        self.start_attempt(app, 1);
    }

    /// Stop the engine for good (app exit).
    pub fn shutdown(&self) {
        self.inner.shutting_down.store(true, Ordering::SeqCst);
        self.stop();
    }

    fn start_attempt(&self, app: &AppHandle, attempt: u32) {
        let generation = self.inner.generation.fetch_add(1, Ordering::SeqCst) + 1;
        self.set_status(app, generation, EngineStatus::Starting { attempt });

        let token = match new_token() {
            Ok(t) => t,
            Err(e) => return self.fail(app, generation, format!("could not generate session token: {e}")),
        };
        let mut child = match engine_command(app, &token).and_then(|mut c| Ok(c.spawn()?)) {
            Ok(child) => child,
            Err(e) => return self.fail(app, generation, format!("could not start the engine: {e}")),
        };

        let stdout = child.stdout.take().expect("stdout is piped");
        let stderr = child.stderr.take().expect("stderr is piped");
        let stdin = child.stdin.take();
        *lock(&self.inner.running) = Some(Running { child, stdin });

        // stderr → our stderr, so engine logs show up in `tauri dev` output.
        thread::spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(std::result::Result::ok) {
                eprintln!("[engine] {line}");
            }
        });

        // stdout → watch for the readiness line, then keep draining.
        let (this, app_handle) = (self.clone(), app.clone());
        thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(std::result::Result::ok) {
                let Some(json) = line.strip_prefix(READY_PREFIX) else {
                    continue;
                };
                match serde_json::from_str::<ReadyLine>(json) {
                    Ok(ready) => this.set_status(
                        &app_handle,
                        generation,
                        EngineStatus::Ready {
                            base_url: format!("http://127.0.0.1:{}", ready.port),
                            token: token.clone(),
                            version: ready.version,
                            pid: ready.pid,
                        },
                    ),
                    Err(e) => eprintln!("[engine] unreadable ready line {json:?}: {e}"),
                }
            }
        });

        let (this, app_handle) = (self.clone(), app.clone());
        thread::spawn(move || this.supervise(&app_handle, generation, attempt));
    }

    /// Wait for the engine to become ready and then to exit; restart or fail.
    fn supervise(&self, app: &AppHandle, generation: u64, attempt: u32) {
        let started = Instant::now();
        let exit_status = loop {
            thread::sleep(POLL_INTERVAL);
            if !self.is_current(generation) {
                return; // replaced or stopped deliberately
            }
            let mut running = lock(&self.inner.running);
            let Some(run) = running.as_mut() else { return };
            match run.child.try_wait() {
                Ok(Some(status)) => {
                    running.take();
                    break status.to_string();
                }
                Ok(None) => {}
                Err(e) => break format!("could not query engine process: {e}"),
            }
            let still_starting = matches!(self.status(), EngineStatus::Starting { .. });
            if still_starting && started.elapsed() > STARTUP_TIMEOUT {
                if let Some(mut run) = running.take() {
                    let _ = run.child.kill();
                    let _ = run.child.wait();
                }
                drop(running);
                return self.fail(
                    app,
                    generation,
                    format!("the engine did not start within {}s", STARTUP_TIMEOUT.as_secs()),
                );
            }
        };

        if self.inner.shutting_down.load(Ordering::SeqCst) || !self.is_current(generation) {
            return;
        }
        eprintln!("[engine] exited unexpectedly ({exit_status}); attempt {attempt}/{MAX_ATTEMPTS}");
        if attempt >= MAX_ATTEMPTS {
            return self.fail(
                app,
                generation,
                format!("the engine stopped unexpectedly ({exit_status})"),
            );
        }
        thread::sleep(Duration::from_secs(u64::from(attempt)));
        if self.is_current(generation) && !self.inner.shutting_down.load(Ordering::SeqCst) {
            self.start_attempt(app, attempt + 1);
        }
    }

    /// Ask the engine to exit by closing its stdin; kill it if it lingers.
    fn stop(&self) {
        // Invalidate the current generation first so its threads stand down.
        self.inner.generation.fetch_add(1, Ordering::SeqCst);
        let Some(mut run) = lock(&self.inner.running).take() else {
            return;
        };
        drop(run.stdin.take());
        let deadline = Instant::now() + SHUTDOWN_GRACE;
        while Instant::now() < deadline {
            if matches!(run.child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = run.child.kill();
        let _ = run.child.wait();
    }

    fn is_current(&self, generation: u64) -> bool {
        self.inner.generation.load(Ordering::SeqCst) == generation
    }

    fn fail(&self, app: &AppHandle, generation: u64, message: String) {
        eprintln!("[engine] {message}");
        self.set_status(app, generation, EngineStatus::Failed { message });
    }

    fn set_status(&self, app: &AppHandle, generation: u64, status: EngineStatus) {
        if !self.is_current(generation) {
            return;
        }
        *lock(&self.inner.status) = Some(status.clone());
        let _ = app.emit(STATUS_EVENT, status);
    }
}

/// 256-bit random token, hex encoded.
fn new_token() -> std::result::Result<String, getrandom::Error> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes)?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

/// Build the command that runs the engine.
///
/// - Release: the PyInstaller bundle shipped in `<resources>/engine/`.
/// - Debug (`tauri dev`): the workspace virtualenv, so engine code changes need
///   no rebuild. `DQ_ENGINE_BIN` overrides this to test a bundled binary.
fn engine_command(app: &AppHandle, token: &str) -> Result<Command> {
    let mut cmd = if cfg!(debug_assertions) {
        dev_engine_command()?
    } else {
        let dir = app.path().resource_dir()?.join("engine");
        let exe = dir.join(if cfg!(windows) { "dq-engine.exe" } else { "dq-engine" });
        let mut cmd = Command::new(exe);
        cmd.current_dir(dir);
        cmd
    };

    cmd.arg("--watch-stdin")
        .env("DQ_ENGINE_TOKEN", token)
        .env("DQ_ENGINE_DATA_DIR", app.path().app_data_dir()?)
        .env("PYTHONUNBUFFERED", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    Ok(cmd)
}

fn dev_engine_command() -> Result<Command> {
    if let Ok(bin) = std::env::var("DQ_ENGINE_BIN") {
        return Ok(Command::new(bin));
    }
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    let python = if cfg!(windows) {
        root.join(".venv/Scripts/python.exe")
    } else {
        root.join(".venv/bin/python")
    };
    if !python.exists() {
        return Err(Error::Message(format!(
            "engine virtualenv not found at {}; run `uv sync --all-packages` in the repository root",
            python.display()
        )));
    }
    let mut cmd = Command::new(python);
    cmd.args(["-m", "engine"]).current_dir(root);
    Ok(cmd)
}
