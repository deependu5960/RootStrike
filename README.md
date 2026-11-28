# ROOTSTRIKE

**Autonomous Offensive Security Intelligence.**

ROOTSTRIKE is an early desktop prototype for security conversations and explicitly requested, locally executed assessments. The Python controller is authoritative: conversational questions do not run tools, assessment requests require an explicit target and approval, and tool processes are started with argument arrays (never an LLM-provided shell command).

## Prototype status

- Python 3.10+ standard-library backend with SQLite persistence and versioned migrations.
- Local browser UI and Tauri 2 desktop wrapper.
- Normal conversation and security questions route separately from assessment tasks. Provider configuration is optional for the UI and required for LLM generated answers/plans.
- OpenAI-compatible Strategic and Operational model settings, including single and hybrid modes.
- Tool registry and safe process engine, with an Nmap adapter. Tools are discovered locally; Nmap is exposed only when found. Launch requires an explicit approval action.
- Assessment targets currently accept a single hostname or IP address. No CIDR ranges or URL scope are accepted by the Nmap adapter.

This is not a production autonomous scanner. Nuclei, SQLmap, FFUF, and Burp are not yet integrated. Never use it against systems without authorization.

## Run the backend and UI

Requires Python 3.10+.

```sh
python3 -m rootstrike.server
```

Then open <http://127.0.0.1:8765>. The server binds to loopback only. Local data and model settings live in the platform user data directory (`~/.local/share/rootstrike` on Linux); set `ROOTSTRIKE_DATA_DIR` to override it.

Configure compatible API endpoints and model names in **Settings**. API keys are saved in the local settings database; this prototype does not use an OS keyring.

## Desktop build

Install Node.js 20+, Rust, and the Tauri Linux prerequisites. Then:

```sh
npm install
npm run tauri:build
```

The current Tauri configuration produces an AppImage and Debian package when run on a supported Linux build host. The desktop wrapper starts the local Python backend automatically. The `.deb` package depends on `python3`; security tools remain independently installed.

## Tests

```sh
cd backend
python3 -m unittest discover -s tests -v
```

## Layout

```text
backend/rootstrike/       API, controller, routing, DB, provider and tools
backend/tests/            backend unit tests
frontend/                 local browser UI
src-tauri/                Tauri desktop wrapper and Debian metadata
scripts/                  packaging helper
```

See [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) for what was built and tested in this environment.

# RootStrike
