"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import SettingsDialog from "./components/SettingsDialog";

const API = "http://127.0.0.1:8765/api";
const api = async (path, options = {}) => {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  return data;
};

function BrandMark() {
  return <svg viewBox="0 0 48 48" role="img" aria-label="ROOTSTRIKE mark" fill="none">
    <path d="M24 4 41 10v12c0 10-6.8 17.7-17 22C13.8 39.7 7 32 7 22V10l17-6Z" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round" />
    <path d="m28.5 9-12 15h8l-4.5 14L34 21h-8l2.5-12Z" fill="currentColor" />
    <path d="m9 17 5-2m20 18 5-2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" opacity=".7" />
  </svg>;
}

function NavIcon({ name }) {
  const paths = {
    chat: <><path d="M5 6.5h14v10H11l-4 3v-3H5z" /><path d="M9 10h6M9 13h4" /></>,
    tasks: <><path d="M7 4h10v16H7z" /><path d="M10 8h4M10 12h4M10 16h3" /></>,
    tools: <><path d="M14 6a5 5 0 0 0-6.6 6.6L4 16l4 4 3.4-3.4A5 5 0 0 0 18 10l-3 3-3-3z" /></>,
    settings: <><path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z" /><path d="m19 13.5 1.5 1.1-1.5 2.6-1.8-.6a7.8 7.8 0 0 1-1.7 1l-.3 1.9h-3l-.4-1.9a7.8 7.8 0 0 1-1.7-1l-1.8.6-1.5-2.6 1.5-1.1a8 8 0 0 1 0-2L5.8 10.4l1.5-2.6 1.8.6a7.8 7.8 0 0 1 1.7-1l.4-1.9h3l.3 1.9a7.8 7.8 0 0 1 1.7 1l1.8-.6 1.5 2.6-1.5 1.1a8 8 0 0 1 0 2Z" /></>,
  };
  return <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}

function Message({ item, onApprove }) {
  const isUser = item.role === "user";
  return <article className={`message ${isUser ? "user" : "assistant"} ${item.task ? "task" : ""} ${item.kind === "error" ? "error" : ""}`}>
    <div className="role">{isUser ? "YOU" : "RS"}</div>
    <div style={{ minWidth: 0, flex: 1 }}>
      <div className="message-main">
      <div className="meta">{item.kind === "task" ? "ASSESSMENT" : item.kind === "error" ? "PROVIDER NOTICE" : isUser ? "YOU" : "ROOTSTRIKE"}</div>
      <div className="body">{item.content}</div>
      {item.requires_approval && <><button className="approval" disabled={item.busy} onClick={() => onApprove(item)}>{item.busy ? "Starting local Nmap…" : "Approve scope & run Nmap"}</button><div className="meta">Execution starts only after your approval.</div></>}
      </div>
    </div>
  </article>;
}

function Welcome({ onPrompt }) {
  const examples = [
    ["↗", "Learn a concept", "Explain XSS vs. CSRF", "Explain the difference between XSS and CSRF."],
    ["⌕", "Understand a tool", "Ask about Nmap", "What is Nmap and how does service detection work?"],
    ["◎", "Start an assessment", "Review scope before execution", "Scan authorized target example.com"],
  ];
  return <div className="welcome"><div className="eyebrow"><span className="spark">✳</span> SECURITY INTELLIGENCE, ON YOUR TERMS</div><h1>What are you<br/><span>investigating?</span></h1><p>Ask a security question or describe an authorized assessment. ROOTSTRIKE keeps conversation and execution separate.</p><div className="suggestions">{examples.map(([icon,title,subtitle,prompt]) => <button key={title} onClick={() => onPrompt(prompt)}><span>{icon}</span><b>{title}</b><small>{subtitle}</small></button>)}</div></div>;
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
        await loadHistory(); await loadTasks();
      } catch {
        if (!live) return;
        setStatus("Starting local controller…");
        retry = window.setTimeout(connect, 1200);
      }
    };
    connect();
    return () => { live = false; window.clearTimeout(retry); };
  }, [loadHistory, loadTasks]);
  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  const send = async (text = prompt) => {
    const value = text.trim(); if (!value || busy) return;
    setPrompt(""); setBusy(true); setMessages((old) => [...old, { role: "user", content: value }]);
    try { const result = await api("/chat", { method: "POST", body: JSON.stringify({ message: value }) }); setMessages((old) => [...old, { role: "assistant", content: result.answer, kind: result.error ? "error" : result.requires_approval ? "task" : "chat", assessment_id: result.assessment_id, requires_approval: result.requires_approval }]); await loadTasks(); }
    catch (error) { setMessages((old) => [...old, { role: "assistant", content: error.message }]); }
    finally { setBusy(false); }
  };

  const approve = async (item) => {
    setMessages((old) => old.map((x) => x === item ? { ...x, busy: true } : x));
    try { const result = await api(`/assessments/${item.assessment_id}/approve`, { method: "POST", body: "{}" }); setMessages((old) => old.map((x) => x.assessment_id === item.assessment_id ? { ...x, busy: false, requires_approval: false, content: `${x.content}\n\nNmap execution status: ${result.status}.` } : x)); showToast("Approved execution recorded."); await loadTasks(); }
    catch (error) { setMessages((old) => old.map((x) => x.assessment_id === item.assessment_id ? { ...x, busy: false } : x)); showToast(error.message); }
  };

  const newConversation = async () => { try { await api("/conversations", { method: "POST", body: "{}" }); setMessages([]); setView("chat"); showToast("New local conversation created."); } catch (error) { showToast(error.message); } };
  const openSettings = async () => { try { setSettings(await api("/settings")); } catch (error) { showToast(error.message); } };
  const saveSettings = async (payload) => {
    try { setSettings(await api("/settings", { method: "POST", body: JSON.stringify(payload) })); showToast("Settings applied and saved locally."); return true; }
    catch (error) { showToast(error.message); return false; }
  };

  const refreshTools = async () => { try { await loadTools(); showToast("Tool registry refreshed."); } catch (error) { showToast(error.message); } };
  const toggleTool = async (tool, enabled) => { try { await api("/tools/enable", { method: "POST", body: JSON.stringify({ name: tool.name, enabled }) }); await loadTools(); } catch (error) { showToast(error.message); } };

  return <div className="app-shell">
    <aside className="sidebar"><div className="brand"><div className="brand-mark"><BrandMark /></div><div><strong>ROOTSTRIKE</strong><span>SECURITY OPERATIONS</span></div></div>
      <button className="new-chat" onClick={newConversation}><span>＋</span> New conversation</button><div className="side-label">WORKSPACE</div>
      {[ ["chat","Intelligence chat"], ["tasks","Assessments"], ["tools","Tool registry"] ].map(([id,label]) => <button key={id} className={`nav-item ${view === id ? "active" : ""}`} onClick={() => { setView(id); if (id === "tasks") loadTasks(); if (id === "tools") loadTools(); }}><span><NavIcon name={id} /></span>{label}{id === "tasks" && <i>{tasks.length}</i>}</button>)}
      <div className="side-bottom"><div className="connection"><b></b><span>LOCAL CONTROLLER</span><small>{status}</small></div><button className="settings-link" onClick={openSettings}><NavIcon name="settings" />Settings</button><div className="version">ROOTSTRIKE <span>0.1.0</span></div></div>
    </aside>
    <main className="main"><header className="topbar"><div className="crumb"><span>WORKSPACE</span><em>/</em><strong>{view === "chat" ? "Intelligence chat" : view === "tasks" ? "Assessments" : "Tool registry"}</strong></div><div className="top-actions"><div className="mode-chip"><span></span> Strategic + operational</div><button className="avatar" title="Local session">RS</button></div></header>
      {view === "chat" && <section className="view chat-view"><div className="messages"><div className="messages-inner">{messages.length === 0 ? <Welcome onPrompt={send}/> : messages.map((item,index) => <Message key={index} item={item} onApprove={approve}/>)}{busy && <div className="typing-indicator"><span></span><span></span><span></span> ROOTSTRIKE is thinking</div>}<div ref={messageEnd}/></div></div><div className="composer-wrap"><div className="composer"><textarea rows="1" placeholder="Ask a question or describe an authorized assessment…" value={prompt} onChange={(event) => setPrompt(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); } }}/><button onClick={() => send()} disabled={busy || !prompt.trim()} aria-label="Send message">↑</button></div><div className="composer-foot"><span><i></i> Conversation is local to this device</span><span>ROOTSTRIKE can make mistakes. Verify security findings.</span></div></div></section>}
      {view === "tasks" && <section className="view panel-view"><div className="panel-heading"><div><div className="eyebrow">EXECUTION HISTORY</div><h1>Assessments</h1><p>Review scope, status, tool activity, and captured evidence.</p></div><button className="outline" onClick={loadTasks}>↻ Refresh</button></div><div className="cards">{tasks.length ? tasks.map((task) => <article className="card" key={task.id}><span className="badge">{task.status}</span><h3 style={{marginTop:13}}>{task.target}</h3><p>{task.objective}</p><p>Task #{task.id}{task.tool_name ? ` · ${task.tool_name} ${task.execution_status || ""}` : ""}</p>{task.parsed_json && <details><summary>Parsed results</summary><pre>{JSON.stringify(JSON.parse(task.parsed_json),null,2)}</pre></details>}{task.evidence_ids && <p>Evidence: {task.evidence_ids.split(",").map((id) => <a key={id} href={`${API}/evidence/${id}`} target="_blank" rel="noreferrer">execution log </a>)}</p>}{task.error && <p>{task.error}</p>}</article>) : <article className="card"><h3>No assessments yet</h3><p>Request an authorized assessment in chat to review a proposed task.</p></article>}</div></section>}
      {view === "tools" && <section className="view panel-view"><div className="panel-heading"><div><div className="eyebrow">LOCAL ENVIRONMENT</div><h1>Tool registry</h1><p>Only detected tools appear as available. Enablement does not execute a tool.</p></div><button className="outline" onClick={refreshTools}>↻ Refresh tools</button></div><div className="cards">{tools.map((tool) => <article className="card" key={tool.name}><span className="badge">{tool.installed ? "DETECTED" : "NOT INSTALLED"}</span><h3 style={{marginTop:13}}>{tool.name}</h3><p>{tool.description}</p><p>{tool.executable ? `${tool.executable} · ${tool.version || ""}` : "Install locally, then refresh."}</p><p>{tool.risk} risk · {tool.output_format}</p>{tool.installed ? <label><input type="checkbox" checked={tool.enabled} onChange={(event) => toggleTool(tool,event.target.checked)}/> Enabled for approved tasks</label> : <p>Debian/Ubuntu: <code>sudo apt install nmap</code></p>}</article>)}</div></section>}
    </main>
    {settings && <SettingsDialog settings={settings} onApply={async (payload) => { if (await saveSettings(payload)) setSettings(null); }} onClose={() => setSettings(null)} />}
    {toast && <div className="toast show">{toast}</div>}
  </div>;
}
