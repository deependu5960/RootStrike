# ROOTSTRIKE implementation report

Updated 2026-11-28.

## Desktop architecture

- The desktop frontend is a Next.js App Router application exported statically into Tauri's webview.
- The Python API is FastAPI/Uvicorn. In development, Tauri starts it with the project virtual environment; on Linux, Tauri starts a self-contained PyInstaller executable bundled as a resource. The user launches and closes one desktop app; Tauri owns backend startup and shutdown.
- `.github/workflows/linux-deb.yml` builds on Ubuntu 22.04, runs backend tests, builds the Linux backend executable and Next static export, runs the Tauri Debian bundler, calculates SHA256, and uploads `ROOTSTRIKE_0.1.0_amd64.deb` with its checksum as a downloadable workflow artifact.

## Implemented behavior

- FastAPI routes expose chat, conversation history, assessment tasks, tool registry, settings, approval, cancellation, evidence, and shutdown.
- SQLite persistence retains conversations, messages, assessments/tasks/dependencies, tool records, executions, evidence references, model settings, and status transitions.
- Intent routing separates ordinary/security questions from assessment requests, status, and task follow-up. Task creation waits for the approval action before tool execution.
- Strategic/Operational OpenAI-compatible model configuration remains in the app. Python validates planner output, tool registration, JSON arguments, and exact target scope.
- Nmap is discovered locally and run through a constrained adapter with an argument vector, bounded timeout, cancellation, XML parsing, and evidence capture.
- Linux package embeds the Next static assets and a Linux-native FastAPI binary. Nmap itself remains separately installed.

## Checks run locally

- Backend unit tests: **19 passed** using the local virtual environment.
- Next.js production static export: **passed** (`frontend/out` generated).
- Next.js + FastAPI live integration: **passed**. The test loaded the Next page, checked CORS from the development origin, routed a cybersecurity question, persisted a scan request as `awaiting_approval`, and confirmed no execution happened before approval.
- PyInstaller executable build and launch on Windows: **passed**. The frozen backend served health/chat requests and shut down through its API. This validates the bundling entry point, but it is not a Linux binary.
- Python compile checks: **passed**.
- Tauri `cargo check` for the available Windows MSVC target: **passed**.

## Linux build and delivery

This development host is Windows, so a Linux PyInstaller binary or Debian package cannot be built locally. GitHub Actions run [46163757833](https://github.com/deependu5960/RootStrike/actions/runs/46163757833) completed successfully: backend tests, Linux PyInstaller executable, Next export, Tauri Debian bundle, package naming, and artifact upload all passed. It uploaded artifact `ROOTSTRIKE_0.1.0_amd64` (40,901,521 bytes), containing the requested `.deb` and `.sha256` file. The workflow now also publishes the package checksum in the run summary and a check annotation. The package has not been installed or launched in a Linux desktop session yet. The official Tauri Linux dependency list is at [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/); Next static export behavior is described in [Next.js static exports](https://nextjs.org/docs/app/guides/static-exports), and PyInstaller builds platform-specific binaries on their target OS per its [platform requirements](https://pyinstaller.org/en/latest/requirements.html).

Expected artifact name: `ROOTSTRIKE_0.1.0_amd64.deb` (with `.sha256`) from the **Build ROOTSTRIKE Debian package** Actions run. Local output path, if built on Linux: `src-tauri/target/release/bundle/deb/ROOTSTRIKE_0.1.0_amd64.deb`.

## Remaining limits

- No actual `.deb` install/remove test has run yet; GitHub Actions is the Linux build path.
- The FastAPI Windows dev backend and Next frontend were exercised together; the packaged Linux executable still needs confirmation from the workflow.
- Provider API calls were not tested with user credentials. API keys are currently stored in local SQLite settings.
- Nuclei, SQLmap, FFUF, and Burp adapters are not implemented; Nmap is the only real tool adapter.
