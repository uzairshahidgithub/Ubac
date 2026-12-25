use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::env;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{mpsc, Arc, Condvar, Mutex};
use std::thread;
use std::time::Duration;
use tauri::{AppHandle, Emitter};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RpcError {
    pub code: String,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub details: Option<String>,
}

impl RpcError {
    pub fn new(code: impl Into<String>, message: impl Into<String>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            details: None,
        }
    }

    pub fn with_details(
        code: impl Into<String>,
        message: impl Into<String>,
        details: impl Into<String>,
    ) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            details: Some(details.into()),
        }
    }
}

#[derive(Debug, Default)]
struct ReadyStatus {
    ready: bool,
    failed: bool,
    asset_base_url: Option<String>,
    failure_message: Option<String>,
}

struct EngineInner {
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
    pending: Mutex<HashMap<String, mpsc::Sender<Result<Value, RpcError>>>>,
    ready: (Mutex<ReadyStatus>, Condvar),
}

#[derive(Clone)]
pub struct EngineState {
    inner: Arc<EngineInner>,
}

impl EngineState {
    pub fn start(app_handle: AppHandle) -> Self {
        let inner = Arc::new(EngineInner {
            child: Mutex::new(None),
            stdin: Mutex::new(None),
            pending: Mutex::new(HashMap::new()),
            ready: (Mutex::new(ReadyStatus::default()), Condvar::new()),
        });

        let state = Self { inner };
        state.spawn_bridge(app_handle);
        state
    }

    fn resolve_python() -> String {
        if let Ok(custom) = env::var("UBAC_PYTHON") {
            let trimmed = custom.trim();
            if !trimmed.is_empty() {
                return trimmed.to_string();
            }
        }
        let sys_py = PathBuf::from("/usr/bin/python3");
        if sys_py.is_file() {
            return sys_py.to_string_lossy().to_string();
        }
        "python3".to_string()
    }

    fn resolve_bridge_script() -> Result<PathBuf, RpcError> {
        if let Ok(explicit) = env::var("UBAC_RPC_BRIDGE") {
            let p = PathBuf::from(explicit.trim());
            if p.is_file() {
                return Ok(p);
            }
        }

        let installed = PathBuf::from("/usr/share/ubac/ubac-gui/rpc_bridge.py");
        if installed.is_file() {
            return Ok(installed);
        }

        let mut roots: Vec<PathBuf> = Vec::new();
        if let Ok(exe) = env::current_exe() {
            if let Some(parent) = exe.parent() {
                roots.push(parent.to_path_buf());
            }
        }
        if let Ok(cwd) = env::current_dir() {
            roots.push(cwd);
        }

        for root in roots {
            for ancestor in root.ancestors() {
                let candidate = ancestor.join("ubac-gui").join("rpc_bridge.py");
                if candidate.is_file() {
                    return Ok(candidate);
                }
            }
        }

        Err(RpcError::new(
            "UBAC-BRIDGE-MISSING",
            "Unable to locate ubac-gui/rpc_bridge.py. Set UBAC_RPC_BRIDGE or install the ubac package.",
        ))
    }

    fn mark_failed(&self, msg: String) {
        let (lock, cvar) = &self.inner.ready;
        if let Ok(mut status) = lock.lock() {
            if !status.ready {
                status.failed = true;
                status.failure_message = Some(msg.clone());
                cvar.notify_all();
            }
        }
        self.fail_all_pending("UBAC-RPC-EXIT", &msg);
    }

    fn fail_all_pending(&self, code: &str, message: &str) {
        if let Ok(mut pending) = self.inner.pending.lock() {
            for (_, tx) in pending.drain() {
                let _ = tx.send(Err(RpcError::new(code, message)));
            }
        }
    }

    fn spawn_bridge(&self, app_handle: AppHandle) {
        let script = match Self::resolve_bridge_script() {
            Ok(p) => p,
            Err(err) => {
                eprintln!("[ubac-desktop] {}: {}", err.code, err.message);
                self.mark_failed(err.message);
                return;
            }
        };

        let python = Self::resolve_python();
        let mut cmd = Command::new(&python);
        cmd.arg(&script)
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());

        let mut child = match cmd.spawn() {
            Ok(c) => c,
            Err(err) => {
                let msg = format!(
                    "Failed to spawn Python bridge ({} {}): {}",
                    python,
                    script.display(),
                    err
                );
                eprintln!("[ubac-desktop] {}", msg);
                self.mark_failed(msg);
                return;
            }
        };

        let stdin = child.stdin.take();
        let stdout = child.stdout.take();

        if let Ok(mut guard) = self.inner.stdin.lock() {
            *guard = stdin;
        }
        if let Ok(mut guard) = self.inner.child.lock() {
            *guard = Some(child);
        }

        if let Some(stdout) = stdout {
            let inner = Arc::clone(&self.inner);
            thread::Builder::new()
                .name("ubac-rpc-reader".to_string())
                .spawn(move || {
                    let reader = BufReader::new(stdout);
                    for line_res in reader.lines() {
                        let line = match line_res {
                            Ok(l) => l,
                            Err(err) => {
                                eprintln!("[ubac-desktop] RPC stdout read error: {}", err);
                                break;
                            }
                        };
                        let trimmed = line.trim();
                        if trimmed.is_empty() {
                            continue;
                        }

                        let payload: Value = match serde_json::from_str(trimmed) {
                            Ok(v) => v,
                            Err(err) => {
                                eprintln!(
                                    "[ubac-desktop] Ignored non-JSON line from bridge ({}): {}",
                                    err, trimmed
                                );
                                continue;
                            }
                        };

                        if payload.get("ready").and_then(Value::as_bool) == Some(true) {
                            let (lock, cvar) = &inner.ready;
                            if let Ok(mut status) = lock.lock() {
                                status.ready = true;
                                status.asset_base_url = payload
                                    .get("assetBaseUrl")
                                    .and_then(Value::as_str)
                                    .map(ToOwned::to_owned);
                                cvar.notify_all();
                            }
                            let _ = app_handle.emit("ubac://ready", &payload);
                            continue;
                        }

                        if payload.get("event").and_then(Value::as_str) == Some("progress") {
                            let _ = app_handle.emit("ubac://progress", &payload);
                            continue;
                        }

                        if let Some(req_id) = payload.get("id").and_then(Value::as_str) {
                            let waiter = inner
                                .pending
                                .lock()
                                .ok()
                                .and_then(|mut map| map.remove(req_id));
                            if let Some(tx) = waiter {
                                if payload.get("ok").and_then(Value::as_bool) == Some(true) {
                                    let result =
                                        payload.get("result").cloned().unwrap_or(Value::Null);
                                    let _ = tx.send(Ok(result));
                                } else {
                                    let err_val = payload.get("error");
                                    let code = err_val
                                        .and_then(|e| e.get("code"))
                                        .and_then(Value::as_str)
                                        .unwrap_or("UBAC-RPC-ERR");
                                    let message = err_val
                                        .and_then(|e| e.get("message"))
                                        .and_then(Value::as_str)
                                        .unwrap_or("Unknown RPC error");
                                    let details = err_val
                                        .and_then(|e| e.get("details"))
                                        .and_then(Value::as_str)
                                        .map(ToOwned::to_owned);
                                    let rpc_err = match details {
                                        Some(d) => RpcError::with_details(code, message, d),
                                        None => RpcError::new(code, message),
                                    };
                                    let _ = tx.send(Err(rpc_err));
                                }
                            }
                        }
                    }

                    // Bridge stdout closed; wake any waiting callers.
                    let (lock, cvar) = &inner.ready;
                    if let Ok(mut status) = lock.lock() {
                        if !status.ready {
                            status.failed = true;
                            status.failure_message
                                .get_or_insert_with(|| "RPC bridge exited before ready".to_string());
                            cvar.notify_all();
                        }
                    }
                    if let Ok(mut stdin_guard) = inner.stdin.lock() {
                        *stdin_guard = None;
                    }
                    if let Ok(mut pending) = inner.pending.lock() {
                        for (_, tx) in pending.drain() {
                            let _ = tx.send(Err(RpcError::new(
                                "UBAC-RPC-EXIT",
                                "Ubac Python backend exited unexpectedly",
                            )));
                        }
                    }
                })
                .ok();
        }
    }

    fn wait_until_ready(&self, timeout: Duration) -> Result<(), RpcError> {
        let (lock, cvar) = &self.inner.ready;
        let guard = lock
            .lock()
            .map_err(|_| RpcError::new("UBAC-RPC-LOCK", "Ready state lock poisoned"))?;
        let (status, wait_res) = cvar
            .wait_timeout_while(guard, timeout, |s| !s.ready && !s.failed)
            .map_err(|_| RpcError::new("UBAC-RPC-LOCK", "Ready state wait failed"))?;
        if status.ready {
            return Ok(());
        }
        if status.failed {
            return Err(RpcError::new(
                "UBAC-RPC-STARTUP",
                status
                    .failure_message
                    .clone()
                    .unwrap_or_else(|| "Ubac Python backend failed to start".to_string()),
            ));
        }
        if wait_res.timed_out() {
            return Err(RpcError::new(
                "UBAC-RPC-TIMEOUT",
                "Timed out waiting for Ubac Python backend to become ready",
            ));
        }
        Ok(())
    }

    #[allow(dead_code)]
    pub fn asset_base_url(&self) -> Option<String> {
        let (lock, _) = &self.inner.ready;
        lock.lock().ok().and_then(|s| s.asset_base_url.clone())
    }

    pub fn call(&self, id: String, method: String, params: Value) -> Result<Value, RpcError> {
        self.wait_until_ready(Duration::from_secs(15))?;

        let (tx, rx) = mpsc::channel();
        {
            let mut pending = self
                .inner
                .pending
                .lock()
                .map_err(|_| RpcError::new("UBAC-RPC-LOCK", "Pending RPC map lock poisoned"))?;
            pending.insert(id.clone(), tx);
        }

        let req_line = match serde_json::to_string(&json!({
            "id": id,
            "method": method,
            "params": params,
        })) {
            Ok(s) => s,
            Err(err) => {
                if let Ok(mut pending) = self.inner.pending.lock() {
                    pending.remove(&id);
                }
                return Err(RpcError::new(
                    "UBAC-RPC-ENCODE",
                    format!("Failed to encode RPC request: {}", err),
                ));
            }
        };

        let write_result = {
            let mut stdin_guard = self
                .inner
                .stdin
                .lock()
                .map_err(|_| RpcError::new("UBAC-RPC-LOCK", "RPC stdin lock poisoned"))?;
            match stdin_guard.as_mut() {
                Some(stdin) => writeln!(stdin, "{}", req_line).and_then(|()| stdin.flush()),
                None => Err(std::io::Error::new(
                    std::io::ErrorKind::BrokenPipe,
                    "RPC bridge stdin is closed",
                )),
            }
        };

        if let Err(err) = write_result {
            if let Ok(mut pending) = self.inner.pending.lock() {
                pending.remove(&id);
            }
            return Err(RpcError::new(
                "UBAC-RPC-IO",
                format!("Failed to send RPC request to Python backend: {}", err),
            ));
        }

        match rx.recv_timeout(Duration::from_secs(300)) {
            Ok(res) => res,
            Err(mpsc::RecvTimeoutError::Timeout) => {
                if let Ok(mut pending) = self.inner.pending.lock() {
                    pending.remove(&id);
                }
                Err(RpcError::new(
                    "UBAC-RPC-TIMEOUT",
                    format!("Timed out waiting for RPC response to {}", method),
                ))
            }
            Err(mpsc::RecvTimeoutError::Disconnected) => Err(RpcError::new(
                "UBAC-RPC-EXIT",
                "RPC bridge disconnected before responding",
            )),
        }
    }

    pub fn shutdown(&self) {
        if let Ok(mut stdin_guard) = self.inner.stdin.lock() {
            *stdin_guard = None;
        }
        self.fail_all_pending("UBAC-RPC-SHUTDOWN", "Application is shutting down");
        if let Ok(mut child_guard) = self.inner.child.lock() {
            if let Some(mut child) = child_guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

impl Drop for EngineInner {
    fn drop(&mut self) {
        if let Ok(mut stdin_guard) = self.stdin.lock() {
            *stdin_guard = None;
        }
        if let Ok(mut child_guard) = self.child.lock() {
            if let Some(mut child) = child_guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}
