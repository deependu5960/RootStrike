# ROOTSTRIKE implementation report

Updated 2026-11-29.

## Desktop architecture

- The desktop frontend is a Next.js App Router application exported statically into Tauri's webview.
- The Python API is FastAPI/Uvicorn. In development, Tauri starts it with the project virtual environment; on Linux, Tauri starts a self-contained PyInstaller executable bundled as a resource. The user launches and closes one desktop app; Tauri owns backend startup and shutdown.
- `.github/workflows/linux-deb.yml` builds on Ubuntu 22.04, runs backend tests, builds the Linux backend executable and Next static export, runs the Tauri Debian bundler, calculates SHA256, and uploads `ROOTSTRIKE_0.1.0_amd64.deb` with its checksum as a downloadable workflow artifact.

## Implemented behavior

- FastAPI routes expose chat, conversation history, assessment tasks, tool registry, settings, approval, cancellation, evidence, and shutdown. The process entry point is now a small `rootstrike.server` launcher; API route wiring lives in `rootstrike.api`.
- SQLite persistence retains conversations, messages, assessments/tasks/dependencies, tool records, executions, evidence references, model settings, and status transitions.
- Intent routing separates ordinary/security questions from assessment requests, status, and task follow-up. Task creation waits for the approval action before tool execution.
- LangChain provider adapters support DeepSeek, Gemini, Claude, and OpenAI through each provider's native integration. Settings provide provider/model dropdowns and per-role API keys, with no OpenAI-compatible base URL field. Model IDs are catalogued in the backend and validated before they are saved.
- Strategic/Operational model settings support single and hybrid modes. Ordinary chat uses the configured model; provider configuration or request errors are saved and shown as explicit setup/error messages. Python validates planner output, tool registration, JSON arguments, and exact target scope.
- Nmap is discovered locally and run through a constrained adapter with an argument vector, bounded timeout, cancellation, XML parsing, and evidence capture.
- Linux package embeds the Next static assets and a Linux-native FastAPI binary. Nmap itself remains separately installed.

## Checks run locally

- Backend unit tests: **19 passed** using the local virtual environment.
- Next.js production static export: **passed** (`frontend/out` generated).
- Next.js + FastAPI live integration: **passed**. The test loaded the Next page, checked CORS from the development origin, routed a cybersecurity question, persisted a scan request as `awaiting_approval`, and confirmed no execution happened before approval.
- PyInstaller executable build and launch on Windows: **passed**. The frozen backend served health/chat requests and shut down through its API. This validates the bundling entry point, but it is not a Linux binary.
- Python compile checks: **passed**.
- Tauri `cargo check` for the available Windows MSVC target: **passed**.

## UI and provider update (2026-11-29)

- Replaced the green palette with the requested dark crimson theme and responsive desktop layout; added clearer empty-chat examples, send/pending states, error styling, and provider settings as a separate component.
- Settings Apply persists and closes the dialog on success; failed saves leave the dialog open. Provider and model selection use dropdowns; blank key fields preserve a key only when the selected provider is unchanged. Legacy generic endpoint keys are not reused for a provider.
- Backend tests: **28 passed** after the UI/provider changes, including FastAPI endpoint tests (run outside the sandbox because its Windows socket pair is restricted). Next.js production build: **passed**.
- All four installed LangChain integrations were constructed locally with dummy keys to check provider-specific initialization. No request was sent to an external model; credentialed provider behavior still needs the user's API key and a live check.
- LangChain dependencies and PyInstaller collection rules are included in the Linux packaging workflow; Actions run `46178444608` verified the expanded package.
- The updated PyInstaller backend executable built on Windows successfully (38,001,606 bytes); a Windows-frozen launch was not part of this check.

## Linux build and delivery

This development host is Windows, so a Linux PyInstaller binary or Debian package cannot be built locally. GitHub Actions run [46183072547](https://github.com/deependu5960/RootStrike/actions/runs/46183072547) for commit `bc8bb5c` completed successfully: backend tests, Linux PyInstaller executable, Next export, Tauri Debian bundle, package naming, checksum, and artifact upload all passed. It uploaded artifact `ROOTSTRIKE_0.1.0_amd64` (66,728,333 bytes), containing the updated `.deb` and `.sha256` file. This run built the package but did not install it in a Linux desktop session. The official Tauri Linux dependency list is at [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/); Next static export behavior is described in [Next.js static exports](https://nextjs.org/docs/app/guides/static-exports), and PyInstaller builds platform-specific binaries on their target OS per its [platform requirements](https://pyinstaller.org/en/latest/requirements.html).

Expected artifact name: `ROOTSTRIKE_0.1.0_amd64.deb` (with `.sha256`) from the **Build ROOTSTRIKE Debian package** Actions run. Local output path, if built on Linux: `src-tauri/target/release/bundle/deb/ROOTSTRIKE_0.1.0_amd64.deb`.

## Remaining limits

- No actual `.deb` install/remove test has run yet; GitHub Actions is the Linux build path.
- The packaged Linux executable and `.deb` build succeeded; launch confirmation for this updated package still needs a Linux desktop session.

## Provider and chat polish (2026-11-29)

- Replaced the retired Gemini 2.5 dropdown entries with current choices; Gemini 3.5 Flash-Lite is the default, with Gemini 3.1 Pro, 3.8 Flash, 3.6 Flash, Gemini 3 Flash Preview, and 3.1 Flash-Lite also available. Saved Gemini 2.5 Pro settings migrate to 3.5 Flash-Lite at startup, and 2.5 Flash migrates to Gemini 3 Flash Preview.
- OpenAI insufficient-credit errors now explain the account billing limit and the billing recovery path. Other Gemini 404 errors tell users to choose an available model in Settings.
- User chat bubbles align to the right and assistant replies to the left. The sidebar uses larger labels and custom SVG navigation and ROOTSTRIKE strike-shield branding.
- Backend tests (**28 passed**), Next static build, and updated `.deb` build all passed. The current downloadable artifact is recorded in the Linux build section above.
- Provider API calls were not tested with user credentials. API keys are currently stored in local SQLite settings.
- Nuclei, SQLmap, FFUF, and Burp adapters are not implemented; Nmap is the only real tool adapter.

## Frontend layout and brand update (2026-11-29)

- Fetched and fast-forwarded to the current GitHub `main` before editing. Integrated the user's modular Next.js layout, sidebar, workspace context, Markdown renderer, settings dialog, and icon components into the packaged `frontend` directory.
- Applied a near-black and crimson palette based on the supplied ROOTSTRIKE emblem, added the emblem to the sidebar and app icon, and styled the `RootStrike` wordmark in Alfa Slab One with `Root` in white and `Strike` in crimson.
- Removed the static first-card highlight so all welcome suggestion cards share the same idle appearance. Settings now close after a successful save and remain open on a failed save.
- Repaired the provided frontend lockfile: the source pinned an unpublished Sharp 0.35.6 Linux musl x64 binary, so Sharp is pinned to published 0.35.5 with a complete cross-platform lock. Configured Next's export directory separately and pointed Tauri at those generated static files.
- Bundled Alfa Slab One locally through Fontsource so the logo typography works inside the desktop webview with its existing content security policy.
- Verification: `npm ci --dry-run --ignore-scripts --offline` and the Next.js production static export **passed** on Windows. The export contains the supplied logo and bundled Alfa Slab One font.
- GitHub Actions identified that `src-tauri/icons/icon.png` was RGB rather than RGBA, which Tauri rejects. Regenerated the Tauri icon from the supplied logo as a 512×512 PNG with four channels and verified `hasAlpha: true`.
- GitHub Actions run [46233664094](https://github.com/deependu5960/RootStrike/actions/runs/46233664094) for commit `cba4ce4` passed backend tests, Linux backend build, Next.js static export, Tauri Debian bundling, checksum generation, and artifact upload. It produced artifact `ROOTSTRIKE_0.1.0_amd64` (69,973,074 bytes) with the `.deb` package and SHA256 file.

## Sidebar and chat visual refinement (2026-11-29)

- Removed the sidebar collapse button; the Ctrl/Cmd+B shortcut remains. The brand emblem is circular, the Alfa Slab One wordmark is larger, and the tagline below it was removed.
- Removed the logo from the welcome/chat area and the `RS` header chip. Chat messages remain aligned as before, with no decorative brand avatars.
- Shifted the interface from pink-red to darker ember red/orange accents. The chat panel and user messages use dark blurred glass surfaces with only a subtle warm glow.
- Verification: Next.js production static export **passed** on Windows. GitHub Actions run [46235800558](https://github.com/deependu5960/RootStrike/actions/runs/46235800558) for commit `1b75e33` passed backend tests, Linux backend build, frontend export, Debian bundling, checksum generation, and artifact upload. It produced artifact `ROOTSTRIKE_0.1.0_amd64` (69,970,670 bytes).

## Chat logo and sidebar correction (2026-11-29)

- Restored the circular ROOTSTRIKE logo beside assistant replies and the assistant typing indicator; no `RS` chip or welcome-area logo was added.
- Increased the sidebar emblem and Alfa Slab One wordmark, kept the `Cyber Security Researcher` line, and removed controller status and version/footer content so only Settings remains in the sidebar bottom area.
- Changed the palette to dark glass black with stronger crimson flame accents.
- Verification: Next.js production static export **passed** on Windows. GitHub Actions run [46237853047](https://github.com/deependu5960/RootStrike/actions/runs/46237853047) for commit `4527d24` passed backend tests, Linux backend build, frontend export, Debian bundling, checksum generation, and artifact upload. It produced artifact `ROOTSTRIKE_0.1.0_amd64` (69,973,352 bytes).
- Wordmark refinement: increased `RootStrike` to 34px with no flex gap, and changed the sidebar's initial state to collapsed. Ctrl/Cmd+B expands it for the current session. Next.js production static export **passed** after these changes.
- Increased the vertical space between the sidebar brand and New conversation button in both expanded and collapsed layouts. Next.js production static export **passed**.

## Code blocks and sidebar spacing (2026-11-29)

- Updated the assistant Markdown renderer to recognize backtick and tilde fenced code blocks (including longer fences and blocks still streaming without a closing fence). Code blocks now show a language label, line numbers, basic syntax colors, horizontal scrolling, and a copy action that preserves the exact source. Model-provided HTML is rendered only as React text; it cannot execute in the chat.
- Added extra vertical separation between the sidebar brand and New conversation button for both expanded and collapsed layouts.
- Verification: `npm run build` in `frontend` **passed** twice, including TypeScript checks and static page generation. No provider API request was needed for this UI change.

## ROOTSTRIKE wordmark size correction (2026-11-29)

- Fixed the title-size override: the shared `.brand-text span` selector was shrinking the `Root` and `Strike` wordmark spans to 10.5px despite the parent title size. Wordmark spans now inherit the 40px desktop / 34px compact title sizing; the subtitle is separately sized at 15px / 13px. `RootStrike` remains joined with white `Root` and crimson `Strike`.
- Verification: Next.js production static build and TypeScript checks **passed** on retry. The first build attempt hit a transient OneDrive `.next` directory `EPERM` during prerender; retry passed.

## Editable code editor in chat (2026-11-29)

- Fenced assistant code now renders in an editable multiline code editor surface with a language badge, line-number gutter, horizontal scrolling, and Tab indentation. Copy copies the edited source. The editor does not execute code or treat generated HTML as page markup.
- Verification: TypeScript `npx tsc --noEmit` **passed**. A full Webpack production build completed successfully before the final Tab-key behavior was added. Later rebuilds compiled and passed TypeScript but failed during prerender/output cleanup with Windows OneDrive `EPERM` errors while unlinking `frontend/.next/server/app/_not-found.segments/_not-found`; the final Tab change is covered by the clean TypeScript check. Linux packaging remains to be checked by GitHub Actions after this commit.

## Black and red reference theme (2026-11-29)

- Applied the supplied ROOTSTRIKE reference palette to the workspace: black canvas and sidebar, fine neutral borders, charcoal navigation and chat bubbles, restrained red active-state and send accents, and matching black code editor/settings surfaces.
- Tuned expanded and compact sidebar logo sizing to 29px and 24px respectively, kept `RootStrike` joined, and retained the subtitle. The collapsed-on-launch behavior remains as previously requested; the logo mark is sized to fit the collapsed rail.
- Verification: `git diff --check` **passed**. This change is CSS-only; no application logic or generated chat content was changed. GitHub Actions will provide the Linux package build after push.

## Glass layout restoration (2026-11-29)

- Removed the vertical sidebar divider and top-header bottom rule. Restored translucent blurred glass on the sidebar, collapsed rail, navigation/settings groups, and chat panel, with a faint black/crimson ambient canvas so the glass remains visible.
- Kept the latest reference palette, the current page structure, and the collapsed-on-launch behavior.
- Verification: `git diff --check` **passed**. CSS-only change; no chat or editor component behavior changed.

## Chat scrolling and responsive code editor (2026-11-29)

- Chat auto-scroll now targets the conversation scroller directly after message updates, coalesces rapid layout updates in one animation frame, and respects reduced-motion preferences. Added contained vertical overscroll and stable scrollbar spacing.
- Constrained the code editor to the available message width and viewport height, retained horizontal source scrolling, improved narrow-screen gutter sizing, and allowed the editor header/footer to wrap without clipping. The gutter continues to follow editor vertical scrolling.
- Verification: `git diff --check` **passed**. No test suite or production build was run for this CSS/scroll refinement.

## ChatGPT-style syntax-highlighted code blocks (2026-11-29)

- Code answers now open in a compact language-labeled preview with syntax colors, line numbers, and Copy. HTML/XML and embedded common HTML tokens, JavaScript/TypeScript, Python, CSS, and JSON receive lightweight highlighting. Source remains rendered as inert React text.
- Added an Edit/Preview toggle so the full original answer is visible by default and can still be changed; Copy uses the current edited value. The preview keeps horizontal scrolling for long source lines and vertical scrolling for long files, with responsive gutter and controls.
- Verification: `npx tsc --noEmit` and `git diff --check` **passed**. Webpack production build was attempted but stopped before compilation because OneDrive returned `EPERM` unlinking `frontend/.next/server/app/_not-found.segments/_not-found`.

## Code block viewer polish (2026-11-29)

- Changed the default code answer view to a compact ChatGPT-style language bar with syntax-colored source, line numbers, Copy, and Edit/Preview controls. The editor view remains available; editing does not replace or discard the model's original source until the user changes it.
- Added language-aware colors for HTML/XML/JSX, JavaScript/TypeScript, CSS, Python, and JSON. Source stays inert text. Preview and edit surfaces remain responsive with independent horizontal and vertical scrolling for long code.
- Verification: `npx tsc --noEmit` and `git diff --check` **passed** after the final code changes. The local Webpack build attempt was blocked before compilation by OneDrive `EPERM` unlinking `frontend/.next/server/app/_not-found.segments/_not-found`; GitHub Actions will build the pushed version.

## Linux sidebar toggle performance (2026-11-29)

- Removed the 260ms `grid-template-columns` animation from the app shell. Ctrl+B now changes the sidebar width without repeatedly relaying out the full chat during the transition, which avoids the stutter caused by grid reflow alongside WebKitGTK glass effects on Linux.
- Verification: CSS-only change; `git diff --check` **passed**. No app logic changed.

## Unified shell, sidebar arrow, and Black Ops One (2026-11-29)

- Unified the app canvas and sidebar base to the same near-black surface so the page no longer reads as a separate-colored area; kept the glass overlays. Removed the nested outline/background from the sidebar Settings control while retaining its surrounding group.
- Added a compact chevron in the sidebar brand area. It calls the shared collapsed state; the arrow flips to indicate expand/collapse. Ctrl+B remains supported and now ignores text inputs, selects, and contenteditable areas. The initial collapsed state is unchanged.
- Replaced Alfa Slab One with the locally bundled Black Ops One font for the joined `RootStrike` wordmark; retained white `Root`, red `Strike`, and the subtitle.
- Verification: `npx tsc --noEmit` and `git diff --check` **passed**. Webpack production export was attempted but Windows OneDrive blocked file creation with `EPERM` at `frontend/.next/static/chunks/next/dist`; Linux packaging remains to be checked by GitHub Actions.

## Collapsed sidebar arrow placement (2026-11-29)

- Repositioned the collapse/expand chevron to the right edge beside the logo only in the collapsed rail. The expanded brand-row placement and shared toggle behavior are unchanged.
- Verification: CSS-only adjustment; `git diff --check` **passed**.

## Sidebar control correction (2026-11-29)

- Removed the sidebar chevron entirely per the user's correction. Ctrl+B / Cmd+B is the only collapse control and continues to ignore text-entry fields.
- Verification: `npx tsc --noEmit` and `git diff --check` **passed**.

## Logo click sidebar toggle (2026-11-29)

- Made the round ROOTSTRIKE logo mark a keyboard-accessible button that toggles the shared sidebar collapsed state. The tooltip and accessible label reflect whether it will expand or collapse; Ctrl+B / Cmd+B remains available.
- Verification: `npx tsc --noEmit` and `git diff --check` **passed**.

## Escaped Gemini HTML fences (2026-11-29)

- Markdown parsing now normalizes fences where each backtick or tilde is escaped individually, so responses like `\\`\\`\\`html` open as code previews instead of plain text. For HTML blocks, it removes Markdown-style escapes before `<` / `>` and escaped HTTP(S) URL colons so the code preview shows valid HTML source.
- Verification: `npx tsc --noEmit` and `git diff --check` **passed**.
