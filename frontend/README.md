# ROOTSTRIKE frontend

Next.js (App Router) UI for the ROOTSTRIKE local controller.

## Run

    npm install
    npm run dev        # http://localhost:3000

The UI talks to the local API at http://127.0.0.1:8765/api — start the backend first.

## Build

    npm run build      # static export in ./out (used by the Tauri build)

## Layout

    app/layout.tsx          shell: sidebar + main area
    app/page.tsx            chat, assessments, tool registry
    app/global.css          theme (dark red, glass)
    components/Sidebar.tsx  collapsible sidebar (Ctrl/Cmd + B)
    components/workspace.tsx shared state + shortcut
    components/Markdown.tsx chat markdown renderer + copy buttons
    components/icons.tsx    SVG icons
    components/SettingsDialog.jsx model settings
