#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use std::{env, io::{Read, Write}, net::TcpStream, path::PathBuf, process::{Child, Command, Stdio}, sync::Mutex, thread, time::{Duration, Instant}};
use tauri::{Manager, State};

struct Backend(Mutex<Option<Child>>);

fn backend_command(app: &tauri::AppHandle) -> Command {
    let resource = app.path().resource_dir().ok();
    let packaged = resource.map(|p| p.join("rootstrike-backend"));
    let source = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../backend");
    let mut cmd = if let Some(binary) = packaged.filter(|p| p.is_file()) {
        Command::new(binary)
    } else {
        let interpreter = python_interpreter(&source);
        let mut command = Command::new(interpreter);
        command.args(["-m", "rootstrike.server"]).current_dir(&source).env("PYTHONPATH", &source);
        command
    };
    cmd.env("ROOTSTRIKE_HOST", "127.0.0.1")
        .env("ROOTSTRIKE_PORT", "8765")
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    cmd
}

fn python_interpreter(source: &PathBuf) -> PathBuf {
    if let Some(path) = env::var_os("ROOTSTRIKE_PYTHON") { return PathBuf::from(path); }
    #[cfg(windows)]
    let local = source.join(".venv/Scripts/python.exe");
    #[cfg(not(windows))]
    let local = source.join(".venv/bin/python3");
    if local.is_file() { return local; }
    PathBuf::from(if cfg!(windows) { "python" } else { "python3" })
}

#[tauri::command]
fn stop_backend(state: State<Backend>) -> Result<(), String> {
    let mut slot = state.0.lock().map_err(|_| "backend state lock failed")?;
    request_backend_shutdown();
    if let Some(mut child) = slot.take() { let _ = child.kill(); let _ = child.wait(); }
    Ok(())
}

fn request_backend_shutdown() {
    if let Ok(mut stream) = TcpStream::connect_timeout(&"127.0.0.1:8765".parse().unwrap(), Duration::from_millis(300)) {
        let request = b"POST /api/shutdown HTTP/1.0\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}";
        let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
        let _ = stream.write_all(request);
        let mut response = String::new();
        let _ = stream.read_to_string(&mut response);
    }
}

fn main() {
    tauri::Builder::default()
        .manage(Backend(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            let child = backend_command(&handle).spawn().map_err(|e| format!("Could not start Python backend: {e}"))?;
            *app.state::<Backend>().0.lock().unwrap() = Some(child);
            let backend_handle = handle.clone();
            thread::spawn(move || {
                let deadline = Instant::now() + Duration::from_secs(20);
                while Instant::now() < deadline {
                    let running = {
                        let state = backend_handle.state::<Backend>();
                        let result = match state.0.lock() {
                            Ok(mut slot) => match slot.as_mut() { Some(child) => child.try_wait().map(|s| s.is_none()).unwrap_or(false), None => false },
                            Err(_) => false,
                        };
                        result
                    };
                    if !running { break; }
                    if let Ok(mut stream) = TcpStream::connect_timeout(&"127.0.0.1:8765".parse().unwrap(), Duration::from_millis(200)) {
                        let _ = stream.set_read_timeout(Some(Duration::from_millis(400)));
                        let _ = stream.write_all(b"GET /api/health HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n");
                        let mut response = String::new();
                        let _ = stream.read_to_string(&mut response);
                        if response.contains("ROOTSTRIKE") {
                            break;
                        }
                    }
                    thread::sleep(Duration::from_millis(250));
                }
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![stop_backend])
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                let state = window.state::<Backend>();
                request_backend_shutdown();
                if let Ok(mut slot) = state.0.lock() {
                    if let Some(mut child) = slot.take() { let _ = child.kill(); let _ = child.wait(); }
                };
            }
        })
        .run(tauri::generate_context!())
        .expect("ROOTSTRIKE failed to start");
}
