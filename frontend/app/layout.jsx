import "../styles.css";
import "./crimson.css";

export const metadata = {
  title: "ROOTSTRIKE — Autonomous Offensive Security Intelligence",
  description: "Local cybersecurity assistant and approved assessment controller.",
};

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
