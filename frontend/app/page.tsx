"use client";

import { memo, useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "../components/icons";
import { CopyButton, Markdown } from "../components/Markdown";
import SettingsDialog from "../components/SettingsDialog";
import WorkflowMonitor from "../components/WorkflowMonitor";
import { useWorkspace } from "../components/workspace";

const API = "http://127.0.0.1:8765/api";
const api = async (path: string, options: any = {}) => {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  return data;
};

const Message = memo(function Message({ item, onApprove }: { item: any; onApprove: (item: any) => void }) {
  const isUser = item.role === "user";
  const content = String(item.content ?? "");
  return (
    <article className={`message ${isUser ? "user" : "assistant"} ${item.task ? "task" : ""}`}>
      {!isUser && <div className="role"><img src="/rootstrike-logo.png" alt="" /></div>}
      <div className="message-main">
        {!isUser && <div className="meta">{item.kind === "task" ? "Assessment" : "Rootstrike"}</div>}
        <div className="body">{isUser ? <div className="plain">{content}</div> : <><Markdown text={content} />{item.streaming && <i className="stream-caret" aria-label="Response streaming" />}</>}</div>
        {item.interrupted && <div className="stream-interrupted">Generation stopped · partial reply saved locally</div>}
        {item.requires_approval && (
          <div className="approval-block">
            <button className="approval" disabled={item.busy} onClick={() => onApprove(item)}>
              {item.busy ? "Starting approved assessment…" : "Approve scope & run assessment"}
            </button>
            <div className="meta">Execution starts only after your approval.</div>
          </div>
        )}
        <div className="msg-actions"><CopyButton text={content} label="Copy" /></div>
      </div>
    </article>
  );
});

function Welcome({ onPrompt }: { onPrompt: (text: string) => void }) {
  const examples = [
    ["book", "Learn a concept", "Explain XSS vs. CSRF", "Explain the difference between XSS and CSRF."],
    ["search", "Understand a tool", "Ask about Nmap", "What is Nmap and how does service detection work?"],
    ["target", "Start an assessment", "Review scope before execution", "Scan authorized target example.com"],
  ];
  return (
    <div className="welcome">
      <div className="eyebrow"><Icon name="shield" size={14} /> Security intelligence, on your terms</div>
      <h1>What are you<br /><span>investigating?</span></h1>
      <p>Ask a security question or describe an authorized assessment. ROOTSTRIKE keeps conversation and execution separate.</p>
      <div className="suggestions">
        {examples.map(([icon, title, subtitle, prompt]) => (
          <button key={title} onClick={() => onPrompt(prompt)}>
            <span className="s-icon"><Icon name={icon} size={18} /></span>
            <b>{title}</b>
            <small>{subtitle}</small>
          </button>
        ))}
      </div>
    </div>
  );
}

export default function Home() {
  const { view, setView, setTasksCount, setStatus, registerActions } = useWorkspace();
  const [messages, setMessages] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);
  const [tools, setTools] = useState<any[]>([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");
  const [settings, setSettings] = useState<any>(null);
  const messagesRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const streamAbort = useRef<AbortController | null>(null);
  const followConversation = useRef(true);

  const showToast = useCallback((text: string) => { setToast(text); window.setTimeout(() => setToast(""), 3000); }, []);
  const loadHistory = useCallback(async () => setMessages((await api("/history")).map((item: any) => ({ ...item, interrupted: item.kind === "interrupted" }))), []);
  const loadTasks = useCallback(async () => setTasks(await api("/tasks")), []);
  const loadTools = useCallback(async () => setTools(await api("/tools")), []);

  useEffect(() => {
    let live = true;
    let retry: number | undefined;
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
  }, [loadHistory, loadTasks, setStatus]);

  // the sidebar changes `view`; refresh the data of the view that opens
  useEffect(() => {
    if (view === "tasks") loadTasks().catch((error) => showToast(error.message));
    if (view === "tools") loadTools().catch((error) => showToast(error.message));
  }, [view, loadTasks, loadTools, showToast]);

  useEffect(() => { setTasksCount(tasks.length); }, [tasks.length, setTasksCount]);
  useEffect(() => {
    const container = messagesRef.current;
    if (!container || !followConversation.current) return;
    const frame = window.requestAnimationFrame(() => {
      const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const streaming = messages[messages.length - 1]?.streaming;
      container.scrollTo({ top: container.scrollHeight, behavior: reduceMotion || streaming ? "auto" : "smooth" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [messages]);
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [prompt]);

  const send = async (text: string = prompt) => {
    const value = text.trim(); if (!value || busy) return;
    setPrompt(""); setBusy(true);
    const localId = `stream-${Date.now()}`;
    const abort = new AbortController(); streamAbort.current = abort;
    setMessages((old) => [...old, { role: "user", content: value }, { id: localId, role: "assistant", content: "", kind: "chat", streaming: true }]);
    try {
      const response = await fetch(`${API}/chat/stream`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: value, stream_id: localId }), signal: abort.signal });
      if (!response.ok) {
        const failure = await response.json();
        throw new Error(failure.detail || `Request failed (${response.status})`);
      }
      if (!response.body) throw new Error("Streaming response is unavailable in this desktop webview.");
      const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
      const consume = (frame: string) => {
        const lines = frame.split("\n");
        const type = lines.find((line) => line.startsWith("event:"))?.slice(6).trim();
        const dataText = lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
        if (!type || !dataText) return;
        const data = JSON.parse(dataText);
        if (type === "content_delta") setMessages((old) => old.map((item) => item.id === localId ? { ...item, content: item.content + String(data.text || "") } : item));
        if (type === "provider_error") setMessages((old) => old.map((item) => item.id === localId ? { ...item, content: item.content || String(data.message || "Provider request failed"), kind: item.content ? item.kind : "error", streaming: false } : item));
        if (type === "stream_cancelled") setMessages((old) => old.map((item) => item.id === localId ? { ...item, streaming: false, interrupted: true } : item));
        if (type === "message_complete") {
          setMessages((old) => old.map((item) => item.id === localId ? { ...item, streaming: false, kind: data.requires_approval ? "task" : item.kind, assessment_id: data.assessment_id, requires_approval: data.requires_approval } : item));
          if (data.requires_approval) loadTasks().catch(() => undefined);
        }
      };
      while (true) {
        const { value: chunk, done } = await reader.read();
        buffer += decoder.decode(chunk || new Uint8Array(), { stream: !done }).replace(/\r\n/g, "\n");
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) >= 0) { consume(buffer.slice(0, boundary)); buffer = buffer.slice(boundary + 2); }
        if (done) break;
      }
      if (buffer.trim()) consume(buffer);
    } catch (error: any) {
      if (error.name === "AbortError") {
        setMessages((old) => old.map((item) => item.id === localId ? { ...item, streaming: false, interrupted: true } : item));
      } else {
        setMessages((old) => old.map((item) => item.id === localId ? { ...item, content: item.content || error.message, kind: item.content ? item.kind : "error", streaming: false } : item));
      }
    } finally { streamAbort.current = null; setBusy(false); }
  };

  const stopResponse = async () => {
    const localId = String(messages[messages.length - 1]?.id || "");
    if (!localId.startsWith("stream-") || !streamAbort.current) return;
    try {
      const response = await fetch(`${API}/chat/stream/${encodeURIComponent(localId)}/cancel`, { method: "POST" });
      if (!response.ok) throw new Error("The active response could not be cancelled.");
    } catch {
      streamAbort.current.abort();
    }
  };

  const approve = useCallback(async (item: any) => {
    setMessages((old) => old.map((x) => x === item ? { ...x, busy: true } : x));
    try {
      const result = await api(`/assessments/${item.assessment_id}/approve`, { method: "POST", body: "{}" });
      setMessages((old) => old.map((x) => x.assessment_id === item.assessment_id ? { ...x, busy: false, requires_approval: false, content: `${x.content}\n\nFirst step status: ${result.status}. Watch the Assessments tab for subsequent result-driven steps.` } : x));
      showToast("Approved execution recorded.");
      await loadTasks();
    }
    catch (error: any) {
      setMessages((old) => old.map((x) => x.assessment_id === item.assessment_id ? { ...x, busy: false } : x));
      showToast(error.message);
    }
  }, [loadTasks, showToast]);

  const newConversation = async () => {
    try { await api("/conversations", { method: "POST", body: "{}" }); setMessages([]); setView("chat"); showToast("New local conversation created."); }
    catch (error: any) { showToast(error.message); }
  };
  const openSettings = async () => { try { setSettings(await api("/settings")); } catch (error: any) { showToast(error.message); } };
  const applySettings = async (payload: any) => {
    try { await api("/settings", { method: "POST", body: JSON.stringify(payload) }); setSettings(null); showToast("Model configuration saved locally."); }
    catch (error: any) { showToast(error.message); }
  };

  // let the sidebar (rendered in layout.tsx) trigger these
  useEffect(() => { registerActions({ newConversation, openSettings }); });

  const refreshTools = async () => { try { await loadTools(); showToast("Tool registry refreshed."); } catch (error: any) { showToast(error.message); } };
  const toggleTool = async (tool: any, enabled: boolean) => {
    try { await api("/tools/enable", { method: "POST", body: JSON.stringify({ name: tool.name, enabled }) }); await loadTools(); }
    catch (error: any) { showToast(error.message); }
  };

  return (
    <>
      <header className="topbar">
        <div className="crumb">
          <span>Workspace</span><u>/</u>
          <strong>{view === "chat" ? "Intelligence chat" : view === "tasks" ? "Assessments" : "Tool registry"}</strong>
        </div>
        <div className="top-actions">
          <div className="mode-chip"><Icon name="activity" size={14} /> Strategic + operational</div>
        </div>
      </header>

      {view === "chat" && (
        <section className="view chat-view">
          <div className="messages" ref={messagesRef} onScroll={(event) => { const el = event.currentTarget; followConversation.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120; }}>
            <div className="messages-inner">
              {messages.length === 0
                ? <Welcome onPrompt={send} />
                : messages.map((item, index) => <Message key={index} item={item} onApprove={approve} />)}
              {busy && messages[messages.length - 1]?.role !== "assistant" && (
                <article className="message assistant">
                  <div className="role"><img src="/rootstrike-logo.png" alt="" /></div>
                  <div className="message-main"><div className="typing"><i></i><i></i><i></i></div></div>
                </article>
              )}
            </div>
          </div>
          <div className="composer-wrap">
            <div className="composer">
              <textarea
                ref={inputRef}
                rows={1}
                placeholder="Ask a question or describe an authorized assessment…"
                value={prompt}
                onChange={(event) => setPrompt(event.target.value)}
                onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); } }}
              />
              <button onClick={() => busy ? stopResponse() : send()} disabled={!busy && !prompt.trim()} aria-label={busy ? "Stop response" : "Send message"}>{busy ? <Icon name="close" size={18} /> : <Icon name="send" size={18} />}</button>
            </div>
            <div className="composer-foot">
              <span><i></i> Conversation is local to this device</span>
              <span>ROOTSTRIKE can make mistakes. Verify security findings.</span>
            </div>
          </div>
        </section>
      )}

      {view === "tasks" && (
        <WorkflowMonitor />
      )}

      {view === "tools" && (
        <section className="view panel-view">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">Local environment</div>
              <h1>Tool registry</h1>
              <p>Only detected tools appear as available. Enablement does not execute a tool.</p>
            </div>
            <button className="outline" onClick={refreshTools}><Icon name="refresh" size={14} /> Refresh tools</button>
          </div>
          <div className="cards">
            {tools.map((tool) => (
              <article className="card" key={tool.name}>
                <span className="badge">{tool.installed ? "Detected" : "Not installed"}</span>
                <h3>{tool.name}</h3>
                <p>{tool.description}</p>
                <p>{tool.executable ? `${tool.executable} · ${tool.version || ""}` : "Install locally, then refresh."}</p>
                <p>{tool.risk} risk · {tool.output_format}</p>
                {tool.installed
                  ? <label><input type="checkbox" checked={tool.enabled} onChange={(event) => toggleTool(tool, event.target.checked)} /> Enabled for approved tasks</label>
                  : <p>{tool.install_guidance || "Install this tool locally, then refresh the registry."}</p>}
              </article>
            ))}
          </div>
        </section>
      )}

      {settings && <SettingsDialog settings={settings} onApply={applySettings} onClose={() => setSettings(null)} />}
      {toast && <div className="toast show">{toast}</div>}
    </>
  );
}
