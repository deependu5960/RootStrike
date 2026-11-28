# ROOTSTRIKE

**Autonomous Offensive Security Intelligence.**

ROOTSTRIKE is a desktop application with one Tauri window, a Next.js frontend, and a FastAPI controller that Tauri starts and stops automatically. The Linux `.deb` contains the static frontend and a self-contained Linux backend executable; users do not need to start two terminals or install Python. Security tools such as Nmap remain separately installed on the user's system.

## Desktop development

Requires Node.js 22+, Rust, Python 3.10+, and the [Tauri Linux or Windows development prerequisites](https://v2.tauri.app/start/prerequisites/).

```sh
npm ci
npm ci --prefix frontend
python -m venv backend/.venv
# Activate backend/.venv, then:
python -m pip install -r backend/requirements.txt
npm run dev
```

`npm run dev` starts the Next.js development server through Tauri. The Rust desktop process starts the FastAPI backend. On Windows, set `ROOTSTRIKE_PYTHON` if the Python executable is not available as `python`.

## Build a Linux Debian package locally

Run this on Debian 12 or Ubuntu 22.04+ with Node.js 22+, Rust, Python 3.12, and Tauri's Linux packages installed:

```sh
sudo apt-get update
sudo apt-get install -y libwebkit2gtk-4.1-dev build-essential curl wget file libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev patchelf
npm ci
npm ci --prefix frontend
python -m pip install -r backend/requirements-build.txt
npm run tauri:build:linux
```

The output is named `src-tauri/target/release/bundle/deb/ROOTSTRIKE_0.1.0_amd64.deb`; its SHA256 is written alongside as `.deb.sha256`.

## Download from GitHub Actions

Every push to `main`, pull request, and manual workflow run builds the Linux package on Ubuntu 22.04. Open the successful **Build ROOTSTRIKE Debian package** workflow run and download the `ROOTSTRIKE_0.1.0_amd64` artifact. It contains the `.deb` and SHA256 file. Artifacts are retained for 30 days.

## Backend and persistence

- Tauri embeds the statically exported Next.js frontend in its webview.
- Tauri starts the bundled FastAPI executable on loopback and shuts it down with the desktop app.
- The source-mode backend can be run with `cd backend && python -m rootstrike.server` after installing `requirements.txt`.
- SQLite settings and conversation/task history persist under the operating system's user data directory. `ROOTSTRIKE_DATA_DIR` overrides this location.
- Configure an OpenAI-compatible Strategic/Operational model in Settings to enable LLM answers and planning. API keys are currently stored in the local database.

## Security scope

Informational chat does not start assessments. An assessment needs a single hostname/IP, is persisted as awaiting approval, and requires a separate approval click before the local Nmap adapter executes. The controller uses argument arrays and bounded timeouts; it never provides unrestricted shell access. Nmap is the only implemented tool adapter. Nuclei, SQLmap, FFUF, and Burp integrations are not included yet.

## Tests

```sh
cd backend
python -m unittest discover -s tests -v
```

## Project structure

```text
frontend/app/             Next.js desktop interface
backend/rootstrike/       FastAPI API, controller, database, and tool adapters
backend/tests/            controller and adapter tests
src-tauri/                Tauri desktop lifecycle and Linux package metadata
.github/workflows/        Linux Debian package build and artifact upload
scripts/                  Linux FastAPI executable and icon build scripts
```
