/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static export artifacts live in .next-rootstrike for Tauri to bundle.
  output: "export",
  poweredByHeader: false,
  images: { unoptimized: true },
  // The desktop workspace keeps generated artifacts separate from the shared .next cache.
  distDir: ".next-rootstrike",
  turbopack: { root: process.cwd() },
};

export default nextConfig;
