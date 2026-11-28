# ROOTSTRIKE implementation report

Updated 2026-11-28. This workspace began intentionally empty except for `.git`; the repository metadata has been preserved.

## Implemented

- Created a ROOTSTRIKE 0.1.0 project using Python 3.10+ standard library, a static professional chat interface, and a Tauri 2 desktop wrapper (`io.rootstrike.desktop`).
- Added SQLite persistence for conversations/messages, assessments/tasks/dependencies, registry entries, executions, evidence references, settings, and a versioned schema migration. User data is stored in the OS data directory and is not bundled with the application.
- Added intent routing for normal chat, cybersecurity questions, explicit assessment requests, follow-ups, task status, and missing-target clarification. Tool questions remain conversational. Assessments persist as `awaiting_approval`; a scan cannot start from the chat message alone.
- Added configurable OpenAI-compatible Strategic and Operational roles with single/hybrid settings. When configured, the Strategic role can propose a bounded plan and the Operational role can select registered tools and generate arguments. Python validates tool names, schema fields, and exact target scope. Without an LLM configuration, ROOTSTRIKE states that it is using a fixed local baseline; it does not fabricate a model response.
- Added tool detection/registry and a generic argument-array subprocess lifecycle with timeout, cancellation, stdout/stderr capture, status persistence, normalized output, and hashed local evidence. Nmap is the only implemented adapter. The tool must be installed locally and explicitly enabled; executing an assessment requires a second explicit approval.
- Added Nmap version detection, constrained single-host/port argument construction, XML parsing, desktop lifecycle management, Debian/AppImage Tauri configuration, original ROOTSTRIKE icon generation, build helper, README, and `.gitignore`.

## Verification performed

- Backend unit tests: **19 passed** using the bundled Python runtime. Coverage includes conversation/task routing, no accidental assessment from security questions, missing-target handling, follow-up without duplicate assessment, SQLite persistence, settings secret retention, Nmap schema/argument validation, and XML parsing.
- Live loopback smoke test: **passed**. Started the Python server, loaded the frontend over HTTP, routed “What is Nmap?” as a question, persisted a requested scan as awaiting approval, and confirmed zero execution records before approval.
- Python `compileall`: passed.
- JavaScript syntax checks (`frontend/app.js`, icon generator): passed.
- JSON manifest parse checks: passed.
- `cargo check --manifest-path src-tauri/Cargo.toml`: passed for the available Windows MSVC target.
- `npm install`: completed; `package-lock.json` is included.

## Not completed / limits

- No Debian package was built or installation-tested. The execution host is Windows (`x86_64-pc-windows-msvc`), `wsl --list --quiet` reports that Windows Subsystem for Linux is not installed, and `dpkg-deb` is unavailable. A Linux build host is required. Tauri's current Debian/Ubuntu prerequisites include `libwebkit2gtk-4.1-dev`, `build-essential`, `curl`, `wget`, `file`, `libxdo-dev`, `libssl-dev`, `libayatana-appindicator3-dev`, and `librsvg2-dev`; see the [official Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) and [Debian bundling guide](https://v2.tauri.app/distribute/debian/). A Debian 12 or Ubuntu 22.04+ build host is a suitable baseline for WebKitGTK 4.1.
- No actual Nmap execution was tested because this Windows environment has no confirmed Nmap installation and the assessment flow correctly requires explicit approval. No external LLM provider was configured, so provider calls were not tested.
- Nuclei, SQLmap, FFUF, and Burp integrations, OS-keyring storage, richer task dependency/retry orchestration, and Linux install/removal verification remain future work. API keys currently reside in local SQLite settings.
- The UI and backend were smoke-tested over loopback, but a full Tauri desktop window was not launched. The Rust project passed `cargo check`.
- No Git remote is configured. No remote was invented and nothing was pushed. GitHub publishing requires a user-configured existing remote.

## Build and publish

On Debian/Ubuntu, install the Tauri prerequisites above, Python 3, Node.js 20+, and Rust; then run `npm install` and `npm run tauri:build`. `scripts/build-deb.sh` copies the generated package to `src-tauri/target/release/bundle/deb/ROOTSTRIKE_0.1.0_amd64.deb` and prints its SHA256. That command was not run here because the current host cannot build Linux packages.

Source folder: this workspace. Expected Linux package path: `src-tauri/target/release/bundle/deb/ROOTSTRIKE_0.1.0_amd64.deb` (not present yet).
