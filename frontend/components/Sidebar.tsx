"use client";

import { Icon } from "./icons";
import { useWorkspace, View } from "./workspace";

const NAV: { id: View; icon: string; label: string }[] = [
  { id: "chat", icon: "chat", label: "Intelligence chat" },
  { id: "tasks", icon: "clipboard", label: "Assessments" },
  { id: "tools", icon: "wrench", label: "Tool registry" },
];

export default function Sidebar() {
  const { view, setView, collapsed, toggleSidebar, tasksCount, status, runAction } = useWorkspace();
  const online = status.startsWith("Connected");
  const toggleLabel = collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)";

  return (
    <aside className="sidebar" aria-label="Primary navigation">
      <div className="brand">
        <div className="brand-mark"><img src="/rootstrike-logo.png" alt="ROOTSTRIKE" /></div>
        <div className="brand-text"><strong aria-label="Rootstrike"><span className="root-word">Root</span><span className="strike-word">Strike</span></strong><span>Offensive security intelligence</span></div>
        <button className="icon-btn collapse-btn" onClick={toggleSidebar} title={toggleLabel} aria-label={toggleLabel} aria-expanded={!collapsed}>
          <Icon name="panel" size={16} />
        </button>
      </div>

      <button className="new-chat" onClick={() => runAction("newConversation")} title="New conversation">
        <Icon name="plus" size={16} /><span>New conversation</span>
      </button>

      <div className="side-label">Workspace</div>
      <nav className="nav">
        {NAV.map((item) => (
          <button
            key={item.id}
            title={item.label}
            className={`nav-item ${view === item.id ? "active" : ""}`}
            aria-current={view === item.id ? "page" : undefined}
            onClick={() => setView(item.id)}
          >
            <Icon name={item.icon} size={17} />
            <em>{item.label}</em>
            {item.id === "tasks" && <i>{tasksCount}</i>}
          </button>
        ))}
      </nav>

      <div className="side-bottom">
        <div className={`connection ${online ? "online" : ""}`} title={status}>
          <b></b><span>Local controller</span><small>{status}</small>
        </div>
        <button className="settings-link" onClick={() => runAction("openSettings")} title="Settings">
          <Icon name="settings" size={17} /><span>Settings</span>
        </button>
        <div className="side-foot">
          <div className="version">ROOTSTRIKE <span>0.1.0</span></div>
          <div className="hint"><kbd>Ctrl</kbd><kbd>B</kbd></div>
        </div>
      </div>
    </aside>
  );
}
