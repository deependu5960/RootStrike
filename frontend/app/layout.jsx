import "../styles.css";
import "./overrides.css";

export const metadata = {
  title: "ROOTSTRIKE — Autonomous Offensive Security Intelligence",
  description: "Local cybersecurity assistant and approved assessment controller.",
};

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
