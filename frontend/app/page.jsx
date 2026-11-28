"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import SettingsDialog from "./components/SettingsDialog";

const API = "http://127.0.0.1:8765/api";

async function api(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  return data;
}

function BrandMark() {
  return (
    <svg viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <path d="M24 3.5 42 10v12c0 10.2-7 18.1-18 22.5C13 40.1 6 32.2 6 22V10l18-6.5Z" stroke="currentColor" strokeWidth="1.8" />
      <path d="m28.4 8.8-13 16.1h8.3L20 39.2l14.7-19.1h-8.1l1.8-11.3Z" fill="currentColor" />
      <path d="m8.7 17.2 4.4-1.6m21.8 17.2 4.4-1.6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" opacity=".65" />
    </svg>
  );
}

const ICONS = {
  chat: <><path d="M4.5 5.5h15v11H11l-4.5 3v-3h-2z" /><path d="M8.5 9.2h7M8.5 12.5h5" /></>,
  tasks: <><rect x="5" y="4" width="14" height="16" rx="2" /><path d="M9 9h6M9 12.5h6M9 16h4" /></>,
  tools: <><path d="M14 5a5 5 0 0 0-6.6 6.6L4 15l5 5 3.4-3.4A5 5 0 0 0 19 10l-3.5 3.5-4-4z" /></>,
  settings: <><path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z" /><path d="m19 13.5 1.4 1-1.6 2.8-1.7-.6a7.7 7.7 0 0 1-1.7 1l-.3 1.8h-3.2l-.3-1.8a7.7 7.7 0 0 1-1.7-1l-1.7.6-1.6-2.8 1.4-1a8 8 0 0 1 0-2l-1.4-1 1.6-2.8 1.7.6a7.7 7.7 0 0 1 1.7-1l.3-1.8h3.2l.3 1.8a7.7 7.7 0 0 1 1.7 1l1.7-.6 1.6 2.8-1.4 1a8 8 0 0 1 0 2Z" /></>,
  spark: <><path d="m12 3 1.8 6.2L20 11l-6.2 1.8L12 19l-1.8-6.2L4 11l6.2-1.8L12 3Z" /><path d="m19 16 .9 2.1L22 19l-2.1.9L19 22l-.9-2.1L16 19l2.1-.9L19 16Z" /></>,
  book: <><path d="M5 5.5A2.5 2.5 0 0 1 7.5 3H20v17H7.5A2.5 2.5 0 0 0 5 22V5.5Z" /><path d="M5 18.5A2.5 2.5 0 0 1 7.5 16H20M9 7h7M9 10h7" /></>,
  scan: <><path d="M4 8V5a1 1 0 0 1 1-1h3m8 0h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3m-8 0H5a1 1 0 0 1-1-1v-3" /><path d="M7 12h10" /></>,
  arrow: <><path d="M5 12h13M13 6l6 6-6 6" /></>,
  plus: <><path d="M12 5v14M5 12h14" /></>,
  chevron: <path d="m9 18 6-6-6-6" />,
};

function Icon({ name, size = 20, className = "" }) {
  return <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[name]}</svg>;
}

function Message({ item, onApprove }) {
  const isUser = item.role === "user";
  const label = item.kind === "task" ? "ASSESSMENT PLAN" : item.kind === "error" ? "PROVIDER NOTICE" : isUser ? "YOU" : "ROOTSTRIKE";

  return (
    <article className={`message ${isUser ? "user" : "assistant"} ${item.kind || ""}`}>
      {!isUser && <div className="message-avatar"><BrandMark /></div>}
      <div className="message-content">
        <div className="message-meta">{label}</div>
        <div className="message-bubble">{item.content}</div>
        {item.requires_approval && (
          <div className="approval-block">
            <button className="approval" disabled={item.busy} onClick={() => onApprove(item)}>
              {item.busy ? "Starting local Nmap…" : "Review scope & approve scan"}
            </button>
            <span>Execution starts only after you approve the scope.</span>
          </div>
        )}
      </div>
      {isUser && <div className="user-avatar">YOU</div>}
    </article>
  );
}

function Welcome({ onPrompt }) {
  const prompts = [
    { icon: "book", eyebrow: "LEARN", title: "Understand a security concept", copy: "Compare XSS and CSRF with practical examples.", prompt: "Explain the difference between XSS and CSRF." },
    { icon: "tools", eyebrow: "EXPLORE", title: "Get to know a tool", copy: "Learn how Nmap service detection works.", prompt: "What is Nmap and how does service detection work?" },
    { icon: "scan", eyebrow: "ASSESS", title: "Plan authorized testing", copy: "Review scope and proposed steps before execution.", prompt: "Scan authorized target example.com" },
  ];

  return (
    <div className="welcome">
      <div className="welcome-kicker"><span className="live-dot" /> LOCAL SECURITY WORKSPACE</div>
      <h1>What are we<br /><span>working on?</span></h1>
      <p>Ask a security question or plan an authorized assessment. ROOTSTRIKE keeps advice and tool execution separate.</p>
      <div className="suggestions">
        {prompts.map((item, index) => (
          <button className="suggestion-card" key={item.eyebrow} onClick={() => onPrompt(item.prompt)} style={{ "--card-order": index }}>
            <span className="suggestion-icon"><Icon name={item.icon} size={21} /></span>
            <span className="suggestion-eyebrow">{item.eyebrow}</span>
            <b>{item.title}</b>
            <small>{item.copy}</small>
            <span className="suggestion-arrow"><Icon name="arrow" size={17} /></span>
          </button>
        ))}
      </div>
    </div>
  );
}

function Sidebar({ view, setView, taskCount, status, modelInfo, onNewChat, onSettings, loadTasks, loadTools }) {
  const navigation = [
    { id: "chat", label: "Intelligence chat", icon: "chat" },
    { id: "tasks", label: "Assessments", icon: "tasks", count: taskCount },
    { id: "tools", label: "Tool registry", icon: "tools" },
  ];
  const providerName = modelInfo?.strategic?.configured
    ? modelInfo.providers?.[modelInfo.strategic.provider]?.label ?? "Model connected"
    : "Set up a model";

  function navigate(id) {
    setView(id);
    if (id === "tasks") loadTasks();
    if (id === "tools") loadTools();
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <div className="brand-lockup">
          <div className="brand-mark"><BrandMark /></div>
          <div className="brand-name"><strong>ROOTSTRIKE</strong><span>SECURITY OPERATIONS</span></div>
          <span className="brand-edition">DESK</span>
        </div>

        <button className="new-chat" onClick={onNewChat}>
          <span className="new-chat-icon"><Icon name="plus" size={19} /></span>
          <span>New conversation</span>
          <kbd>⌘ K</kbd>
        </button>

        <div className="nav-section">
          <div className="nav-heading">WORKSPACE <span>01</span></div>
          <nav className="nav-list" aria-label="Workspace">
            {navigation.map((item) => (
              <button key={item.id} className={`nav-item ${view === item.id ? "active" : ""}`} onClick={() => navigate(item.id)}>
                <span className="nav-icon"><Icon name={item.icon} size={20} /></span>
                <span className="nav-label">{item.label}</span>
                {item.count > 0 && <span className="nav-count">{item.count}</span>}
                {view === item.id && <span className="nav-indicator" />}
              </button>
            ))}
          </nav>
        </div>

        <div className="sidebar-note">
          <div className="sidebar-note-icon"><Icon name="spark" size={18} /></div>
          <div><strong>Stay in control</strong><p>Review assessment scope before any tool runs.</p></div>
        </div>
      </div>

      <div className="sidebar-bottom">
        <button className="model-card" onClick={onSettings}>
          <span className={`model-status ${modelInfo?.strategic?.configured ? "ready" : ""}`} />
          <span className="model-card-copy"><small>AI PROVIDER</small><strong>{providerName}</strong></span>
          <Icon name="chevron" size={16} />
        </button>
        <div className={`controller-status ${status.startsWith("Connected") ? "connected" : ""}`}>
          <span className="controller-orb" />
          <span><strong>Local controller</strong><small>{status}</small></span>
        </div>
        <div className="sidebar-footer"><span>ROOTSTRIKE <i>0.1.0</i></span><button onClick={onSettings} aria-label="Open settings"><Icon name="settings" size={17} /></button></div>
      </div>
    </aside>
  );
}

function PageHeader({ view, status, onNewChat }) {
  const titles = { chat: ["INTELLIGENCE", "Security workspace"], tasks: ["OPERATIONS", "Assessments"], tools: ["ENVIRONMENT", "Tool registry"] };
  const [kicker, title] = titles[view];

  return (
    <header className="topbar">
      <div className="page-identity"><span>{kicker}</span><h2>{title}</h2></div>
      <div className="topbar-actions">
        <div className={`connection-pill ${status.startsWith("Connected") ? "online" : ""}`}><i />{status.startsWith("Connected") ? "Controller online" : "Connecting to controller"}</div>
        {view === "chat" && <button className="topbar-new" onClick={onNewChat}><Icon name="plus" size={17} /><span>New chat</span></button>}
        <div className="topbar-avatar"><BrandMark /></div>
      </div>
    </header>
  );
}

function TaskPanel({ tasks, onRefresh }) {
  return (
    <section className="panel-view">
      <div className="panel-heading"><div><span className="panel-kicker">EXECUTION HISTORY</span><h1>Assessments</h1><p>Review target scope, execution status, and captured evidence.</p></div><button className="outline" onClick={onRefresh}>Refresh <span>↻</span></button></div>
      <div className="cards">
        {tasks.length ? tasks.map((task) => (
          <article className="card task-card" key={task.id}>
            <div className="card-topline"><span className="card-icon"><Icon name="scan" size={19} /></span><span className="badge">{task.status}</span></div>
            <h3>{task.target}</h3><p>{task.objective}</p>
            <div className="task-meta">ASSESSMENT #{task.id}{task.tool_name ? ` · ${task.tool_name} ${task.execution_status || ""}` : ""}</div>
            {task.parsed_json && <details><summary>Parsed results</summary><pre>{task.parsed_json}</pre></details>}
            {task.evidence_ids && <p className="evidence-links">Evidence: {task.evidence_ids.split(",").map((id) => <a key={id} href={`${API}/evidence/${id}`} target="_blank" rel="noreferrer">execution log</a>)}</p>}
            {task.error && <p className="task-error">{task.error}</p>}
          </article>
        )) : <article className="empty-panel"><div className="empty-icon"><Icon name="tasks" size={23} /></div><h3>No assessments yet</h3><p>Describe an authorized target in chat. ROOTSTRIKE will prepare a scoped plan for your review.</p><button className="outline" onClick={() => window.dispatchEvent(new CustomEvent("rootstrike:navigate-chat"))}>Go to chat <Icon name="arrow" size={16} /></button></article>}
      </div>
    </section>
  );
}

function ToolPanel({ tools, onRefresh, onToggle }) {
  return (
    <section className="panel-view">
      <div className="panel-heading"><div><span className="panel-kicker">LOCAL ENVIRONMENT</span><h1>Tool registry</h1><p>Detected tools are available for approved task plans. Enabling a tool does not run it.</p></div><button className="outline" onClick={onRefresh}>Refresh tools <span>↻</span></button></div>
      <div className="cards">
        {tools.map((tool) => (
          <article className="card tool-card" key={tool.name}>
            <div className="card-topline"><span className="card-icon"><Icon name="tools" size={19} /></span><span className={`badge ${tool.installed ? "" : "muted-badge"}`}>{tool.installed ? "DETECTED" : "NOT INSTALLED"}</span></div>
            <h3>{tool.name}</h3><p>{tool.description}</p>
            <div className="tool-meta">{tool.executable ? `${tool.executable} · ${tool.version || "version unknown"}` : "Install locally, then refresh."}</div>
            <div className="tool-meta">{tool.risk} risk · {tool.output_format}</div>
            {tool.installed ? <label className="tool-toggle"><input type="checkbox" checked={tool.enabled} onChange={(event) => onToggle(tool, event.target.checked)} /><span>Enabled for approved tasks</span></label> : <p className="install-hint">Debian/Ubuntu: <code>sudo apt install nmap</code></p>}
          </article>
        ))}
      </div>
    </section>
  );
}

export default function Home() {
  const [view, setView] = useState("chat");
  const [messages, setMessages] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [tools, setTools] = useState([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Connecting");
  const [toast, setToast] = useState("");
  const [modelInfo, setModelInfo] = useState(null);
  const [settings, setSettings] = useState(null);
  const messageEnd = useRef(null);

  const showToast = (text) => { setToast(text); window.setTimeout(() => setToast(""), 3000); };
  const loadHistory = useCallback(async () => setMessages(await api("/history")), []);
  const loadTasks = useCallback(async () => setTasks(await api("/tasks")), []);
  const loadTools = useCallback(async () => setTools(await api("/tools")), []);

  useEffect(() => {
    let live = true;
    let retry;
    const connect = async () => {
      try {
        await api("/health");
        if (!live) return;
        setStatus("Connected · local API");
        const [history, assessments, preferences] = await Promise.all([api("/history"), api("/tasks"), api("/settings")]);
        if (!live) return;
        setMessages(history);
        setTasks(assessments);
        setModelInfo(preferences);
      } catch {
        if (!live) return;
        setStatus("Starting local controller…");
        retry = window.setTimeout(connect, 1200);
      }
    };
    connect();
    return () => { live = false; window.clearTimeout(retry); };
  }, []);

  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);
  useEffect(() => {
    const handleNavigate = () => setView("chat");
    window.addEventListener("rootstrike:navigate-chat", handleNavigate);
    return () => window.removeEventListener("rootstrike:navigate-chat", handleNavigate);
  }, []);

  const send = async (text = prompt) => {
    const value = text.trim();
    if (!value || busy) return;
    setPrompt("");
    setBusy(true);
    setMessages((old) => [...old, { role: "user", content: value }]);
    try {
      const result = await api("/chat", { method: "POST", body: JSON.stringify({ message: value }) });
      setMessages((old) => [...old, { role: "assistant", content: result.answer, kind: result.error ? "error" : result.requires_approval ? "task" : "chat", assessment_id: result.assessment_id, requires_approval: result.requires_approval }]);
      await loadTasks();
    } catch (error) {
      setMessages((old) => [...old, { role: "assistant", kind: "error", content: error.message }]);
    } finally {
      setBusy(false);
    }
  };

  const approve = async (item) => {
    setMessages((old) => old.map((message) => message === item ? { ...message, busy: true } : message));
    try {
      const result = await api(`/assessments/${item.assessment_id}/approve`, { method: "POST", body: "{}" });
      setMessages((old) => old.map((message) => message.assessment_id === item.assessment_id ? { ...message, busy: false, requires_approval: false, content: `${message.content}\n\nNmap execution status: ${result.status}.` } : message));
      showToast("Approved execution recorded.");
      await loadTasks();
    } catch (error) {
      setMessages((old) => old.map((message) => message.assessment_id === item.assessment_id ? { ...message, busy: false } : message));
      showToast(error.message);
    }
  };

  const newConversation = async () => {
    try {
      await api("/conversations", { method: "POST", body: "{}" });
      setMessages([]);
      setView("chat");
      showToast("New local conversation created.");
    } catch (error) { showToast(error.message); }
  };

  const openSettings = async () => {
    try { setSettings(await api("/settings")); }
    catch (error) { showToast(error.message); }
  };

  const saveSettings = async (payload) => {
    try {
      const saved = await api("/settings", { method: "POST", body: JSON.stringify(payload) });
      setModelInfo(saved);
      setSettings(saved);
      showToast("Settings applied and saved locally.");
      return true;
    } catch (error) { showToast(error.message); return false; }
  };

  const refreshTools = async () => { try { await loadTools(); showToast("Tool registry refreshed."); } catch (error) { showToast(error.message); } };
  const toggleTool = async (tool, enabled) => { try { await api("/tools/enable", { method: "POST", body: JSON.stringify({ name: tool.name, enabled }) }); await loadTools(); } catch (error) { showToast(error.message); } };

  return (
    <div className="app-shell">
      <Sidebar view={view} setView={setView} taskCount={tasks.length} status={status} modelInfo={modelInfo} onNewChat={newConversation} onSettings={openSettings} loadTasks={loadTasks} loadTools={loadTools} />
      <main className="main-area">
        <PageHeader view={view} status={status} onNewChat={newConversation} />
        {view === "chat" && (
          <section className="chat-layout">
            <div className="chat-scroll-area">
              <div className={`messages-inner ${messages.length === 0 ? "is-empty" : ""}`}>
                {messages.length === 0 ? <Welcome onPrompt={send} /> : messages.map((item, index) => <Message key={`${item.id ?? "local"}-${index}`} item={item} onApprove={approve} />)}
                {busy && <div className="thinking-row"><div className="thinking-avatar"><BrandMark /></div><span className="thinking-dots"><i /><i /><i /></span><span>ROOTSTRIKE is thinking</span></div>}
                <div ref={messageEnd} />
              </div>
            </div>
            <div className="composer-dock">
              <div className="composer">
                <textarea rows={1} placeholder="Ask a question or describe an authorized assessment…" value={prompt} onChange={(event) => setPrompt(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); } }} />
                <div className="composer-actions"><span>↵ Send <i>·</i> ⇧↵ New line</span><button onClick={() => send()} disabled={busy || !prompt.trim()} aria-label="Send message"><Icon name="arrow" size={20} /></button></div>
              </div>
              <div className="composer-foot"><span><i /> Your conversations stay on this device</span><span>Verify security findings before acting on them.</span></div>
            </div>
          </section>
        )}
        {view === "tasks" && <TaskPanel tasks={tasks} onRefresh={loadTasks} />}
        {view === "tools" && <ToolPanel tools={tools} onRefresh={refreshTools} onToggle={toggleTool} />}
      </main>
      {settings && <SettingsDialog settings={settings} onApply={async (payload) => { if (await saveSettings(payload)) setSettings(null); }} onClose={() => setSettings(null)} />}
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );
}
