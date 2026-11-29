"use client";

import { Icon } from "./icons";
import { useWorkspace, View } from "./workspace";

const NAV: { id: View; icon: string; label: string }[] = [
  { id: "chat", icon: "chat", label: "Intelligence chat" },
  { id: "tasks", icon: "clipboard", label: "Assessments" },
  { id: "tools", icon: "wrench", label: "Tool registry" },
];

export default function Sidebar() {
  const { view, setView, collapsed, toggleSidebar, tasksCount, runAction } = useWorkspace();

  return (
    <aside className="sidebar" aria-label="Primary navigation">
      <div className="brand">
        <button
          className="brand-mark"
          type="button"
          onClick={toggleSidebar}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
        >
          <img src="/rootstrike-logo.png" alt="" />
        </button>
        <div className="brand-text">
          <strong aria-label="Rootstrike"><span className="root-word">Root</span><span className="strike-word">Strike</span></strong>
          <span>Cyber Security Researcher</span>
        </div>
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
        <button className="settings-link" onClick={() => runAction("openSettings")} title="Settings">
          <Icon name="settings" size={17} /><span>Settings</span>
        </button>
      </div>
    </aside>
  );
}
