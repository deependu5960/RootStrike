import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "@fontsource/alfa-slab-one/latin-400.css";
import "./global.css";
import Sidebar from "../components/Sidebar";
import { WorkspaceProvider } from "../components/workspace";

export const metadata: Metadata = {
  title: "ROOTSTRIKE — Autonomous Offensive Security Intelligence",
  description: "Local cybersecurity assistant and approved assessment controller.",
  icons: { icon: "/rootstrike-logo.png", apple: "/rootstrike-logo.png" },
};

export const viewport: Viewport = {
  themeColor: "#080608",
  colorScheme: "dark",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <WorkspaceProvider>
          <Sidebar />
          <main className="main">{children}</main>
        </WorkspaceProvider>
      </body>
    </html>
  );
}
