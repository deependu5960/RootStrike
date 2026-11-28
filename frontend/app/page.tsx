"use client";

import { FormEvent, ReactNode, useCallback, useEffect, useRef, useState } from "react";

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

/* ───────────────────────── SVG icons ───────────────────────── */

const ICONS: Record<string, ReactNode> = {
  plus: <path d="M5 12h14M12 5v14" />,
  chat: <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />,
  clipboard: (
    <>
      <rect x="8" y="2" width="8" height="4" rx="1" />
      <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
      <path d="M12 11h4M12 16h4M8 11h.01M8 16h.01" />
    </>
  ),
  wrench: (
    <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
  ),
  settings: (
    <>
      <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  copy: (
    <>
      <rect x="9" y="9" width="13" height="13" rx="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </>
  ),
  check: <path d="M20 6 9 17l-5-5" />,
  send: <path d="M12 19V5M5 12l7-7 7 7" />,
  close: <path d="M18 6 6 18M6 6l12 12" />,
  refresh: (
    <>
      <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
      <path d="M21 3v5h-5" />
    </>
  ),
  book: (
    <>
      <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
      <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="8" />
      <path d="m21 21-4.3-4.3" />
    </>
  ),
  target: (
    <>
      <circle cx="12" cy="12" r="10" />
      <circle cx="12" cy="12" r="6" />
      <circle cx="12" cy="12" r="2" />
    </>
  ),
  shield: (
    <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
  ),
  activity: (
    <path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2" />
  ),
};

function Icon({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg
      className="icon"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICONS[name]}
    </svg>
  );
}

/* ───────────────────────── copy helper ───────────────────────── */

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    document.body.removeChild(area);
  }
}

function CopyButton({ text, label = "Copy", className = "" }: { text: string; label?: string; className?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className={`copy-btn ${done ? "done" : ""} ${className}`}
      title={done ? "Copied" : label}
      aria-label={label}
      onClick={async () => {
        await copyText(text);
        setDone(true);
        window.setTimeout(() => setDone(false), 1600);
      }}
    >
      <Icon name={done ? "check" : "copy"} size={14} />
      <span>{done ? "Copied" : label}</span>
    </button>
  );
}

/* ───────────────────────── markdown renderer ─────────────────────────
   Small, dependency-free renderer. Builds React elements only (no raw HTML),
   so model output cannot inject markup. */

const INLINE_RE =
  /(`[^`\n]+`)|(\*\*[^*\n]+?\*\*)|(__[^_\n]+?__)|(\*[^*\s][^*\n]*?\*)|(\b_[^_\s][^_\n]*?_\b)|(\[[^\]\n]+\]\(https?:\/\/[^)\s]+\))|(https?:\/\/[^\s<>)]+)/g;

function renderInline(text: string, key = "i"): ReactNode[] {
  const out: ReactNode[] = [];
  const re = new RegExp(INLINE_RE.source, "g");
  let last = 0;
  let n = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    let token = m[0];
    if (m[7]) {
      const trimmed = token.replace(/[.,;:!?]+$/, "");
      re.lastIndex = m.index + trimmed.length;
      token = trimmed;
    }
    if (m.index > last) out.push(text.slice(last, m.index));
    const k = `${key}-${n++}`;
    if (m[1]) out.push(<code key={k}>{token.slice(1, -1)}</code>);
    else if (m[2] || m[3]) out.push(<strong key={k}>{renderInline(token.slice(2, -2), k)}</strong>);
    else if (m[4] || m[5]) out.push(<em key={k}>{renderInline(token.slice(1, -1), k)}</em>);
    else if (m[6]) {
      const parts = /^\[([^\]]+)\]\((.+)\)$/.exec(token);
      if (parts) {
        out.push(
          <a key={k} href={parts[2]} target="_blank" rel="noreferrer noopener">
            {renderInline(parts[1], k)}
          </a>
        );
      } else out.push(token);
    } else {
      out.push(
        <a key={k} href={token} target="_blank" rel="noreferrer noopener">
          {token}
        </a>
      );
    }
    last = m.index + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function withBreaks(text: string, key: string): ReactNode[] {
  const lines = text.split("\n");
  const out: ReactNode[] = [];
  lines.forEach((line, idx) => {
    if (idx > 0) out.push(<br key={`${key}-br-${idx}`} />);
    out.push(...renderInline(line, `${key}-${idx}`));
  });
  return out;
}

function CodeBlock({ code, lang }: { code: string; lang: string }) {
  return (
    <div className="code-block">
      <div className="code-head">
        <span>{lang || "text"}</span>
        <CopyButton text={code} label="Copy code" />
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}

type Item = { indent: number; ordered: boolean; num: number; text: string; kids: Item[] };

function renderItems(list: Item[], key: string): ReactNode {
  const groups: Item[][] = [];
  for (const it of list) {
    const lastGroup = groups[groups.length - 1];
    if (lastGroup && lastGroup[0].ordered === it.ordered) lastGroup.push(it);
    else groups.push([it]);
  }
  return groups.map((group, gi) => {
    const children = group.map((it, ii) => (
      <li key={`${key}-${gi}-${ii}`}>
        {withBreaks(it.text, `${key}-${gi}-${ii}`)}
        {it.kids.length > 0 && renderItems(it.kids, `${key}-${gi}-${ii}`)}
      </li>
    ));
    return group[0].ordered ? (
      <ol key={`${key}-${gi}`} start={group[0].num}>{children}</ol>
    ) : (
      <ul key={`${key}-${gi}`}>{children}</ul>
    );
  });
}

const LI_RE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const HR_RE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const FENCE_RE = /^\s*```\s*([\w+#.-]*)\s*$/;
const HEADING_RE = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const TABLE_SEP_RE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const splitRow = (row: string) => row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

function Markdown({ text }: { text: string }) {
  const lines = String(text ?? "").replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  const isTableStart = (idx: number) =>
    idx + 1 < lines.length && lines[idx].includes("|") && lines[idx + 1].includes("|") && TABLE_SEP_RE.test(lines[idx + 1]);
  const startsBlock = (idx: number) => {
    const l = lines[idx];
    return FENCE_RE.test(l) || HEADING_RE.test(l) || HR_RE.test(l) || /^\s*>/.test(l) || LI_RE.test(l) || isTableStart(idx);
  };

  let i = 0;
  let b = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    const key = `b${b++}`;

    const fence = FENCE_RE.exec(line);
    if (fence) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) buf.push(lines[i++]);
      i++;
      blocks.push(<CodeBlock key={key} lang={fence[1]} code={buf.join("\n")} />);
      continue;
    }

    const heading = HEADING_RE.exec(line);
    if (heading) {
      const Tag = `h${Math.min(heading[1].length + 1, 5)}` as "h2";
      blocks.push(<Tag key={key}>{renderInline(heading[2], key)}</Tag>);
      i++;
      continue;
    }

    if (HR_RE.test(line)) { blocks.push(<hr key={key} />); i++; continue; }

    if (/^\s*>/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      blocks.push(<blockquote key={key}><Markdown text={buf.join("\n")} /></blockquote>);
      continue;
    }

    if (isTableStart(i)) {
      const head = splitRow(lines[i]);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) rows.push(splitRow(lines[i++]));
      blocks.push(
        <div className="table-wrap" key={key}>
          <table>
            <thead><tr>{head.map((c, ci) => <th key={ci}>{renderInline(c, `${key}-h${ci}`)}</th>)}</tr></thead>
            <tbody>
              {rows.map((r, ri) => (
                <tr key={ri}>{r.map((c, ci) => <td key={ci}>{renderInline(c, `${key}-${ri}-${ci}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    if (LI_RE.test(line)) {
      const items: Item[] = [];
      while (i < lines.length) {
        const l = lines[i];
        const m = LI_RE.exec(l);
        if (m && !HR_RE.test(l)) {
          items.push({ indent: m[1].replace(/\t/g, "    ").length, ordered: /\d/.test(m[2]), num: parseInt(m[2], 10) || 1, text: m[3], kids: [] });
          i++;
          continue;
        }
        if (!l.trim()) {
          let j = i + 1;
          while (j < lines.length && !lines[j].trim()) j++;
          if (j < lines.length && LI_RE.test(lines[j]) && !HR_RE.test(lines[j])) { i = j; continue; }
          break;
        }
        if (/^\s{2,}\S/.test(l) && items.length) { items[items.length - 1].text += "\n" + l.trim(); i++; continue; }
        break;
      }
      const root: Item[] = [];
      const stack: Item[] = [];
      for (const it of items) {
        while (stack.length && stack[stack.length - 1].indent >= it.indent) stack.pop();
        if (stack.length) stack[stack.length - 1].kids.push(it);
        else root.push(it);
        stack.push(it);
      }
      blocks.push(<div key={key}>{renderItems(root, key)}</div>);
      continue;
    }

    const buf: string[] = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !startsBlock(i)) buf.push(lines[i++]);
    blocks.push(<p key={key}>{withBreaks(buf.join("\n"), key)}</p>);
  }
  return <div className="md">{blocks}</div>;
}

/* ───────────────────────── chat pieces ───────────────────────── */

function Message({ item, onApprove }: { item: any; onApprove: (item: any) => void }) {
  const isUser = item.role === "user";
  const content = String(item.content ?? "");
  return (
    <article className={`message ${isUser ? "user" : "assistant"} ${item.task ? "task" : ""}`}>
      {!isUser && <div className="role"><Icon name="shield" size={16} /></div>}
      <div className="message-main">
        {!isUser && <div className="meta">{item.kind === "task" ? "Assessment" : "Rootstrike"}</div>}
        <div className="body">{isUser ? <div className="plain">{content}</div> : <Markdown text={content} />}</div>
        {item.requires_approval && (
          <div className="approval-block">
            <button className="approval" disabled={item.busy} onClick={() => onApprove(item)}>
              {item.busy ? "Starting local Nmap…" : "Approve scope & run Nmap"}
            </button>
            <div className="meta">Execution starts only after your approval.</div>
          </div>
        )}
        <div className="msg-actions"><CopyButton text={content} label="Copy" /></div>
      </div>
    </article>
  );
}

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

/* ───────────────────────── page ───────────────────────── */

export default function Home() {
  const [view, setView] = useState("chat");
  const [messages, setMessages] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);
  const [tools, setTools] = useState<any[]>([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Connecting");
  const [toast, setToast] = useState("");
  const [settings, setSettings] = useState<any>(null);
  const messageEnd = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const showToast = (text: string) => { setToast(text); window.setTimeout(() => setToast(""), 3000); };
  const loadHistory = useCallback(async () => setMessages(await api("/history")), []);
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
  }, [loadHistory, loadTasks]);
  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [prompt]);

  const send = async (text: string = prompt) => {
    const value = text.trim(); if (!value || busy) return;
    setPrompt(""); setBusy(true); setMessages((old) => [...old, { role: "user", content: value }]);
    try {
      const result = await api("/chat", { method: "POST", body: JSON.stringify({ message: value }) });
      setMessages((old) => [...old, { role: "assistant", content: result.answer, kind: result.requires_approval ? "task" : "chat", assessment_id: result.assessment_id, requires_approval: result.requires_approval }]);
      await loadTasks();
    }
    catch (error: any) { setMessages((old) => [...old, { role: "assistant", content: error.message }]); }
    finally { setBusy(false); }
  };

  const approve = async (item: any) => {
    setMessages((old) => old.map((x) => x === item ? { ...x, busy: true } : x));
    try {
      const result = await api(`/assessments/${item.assessment_id}/approve`, { method: "POST", body: "{}" });
      setMessages((old) => old.map((x) => x.assessment_id === item.assessment_id ? { ...x, busy: false, requires_approval: false, content: `${x.content}\n\nNmap execution status: ${result.status}.` } : x));
      showToast("Approved execution recorded.");
      await loadTasks();
    }
    catch (error: any) {
      setMessages((old) => old.map((x) => x.assessment_id === item.assessment_id ? { ...x, busy: false } : x));
      showToast(error.message);
    }
  };

  const newConversation = async () => {
    try { await api("/conversations", { method: "POST", body: "{}" }); setMessages([]); setView("chat"); showToast("New local conversation created."); }
    catch (error: any) { showToast(error.message); }
  };
  const openSettings = async () => { try { setSettings(await api("/settings")); } catch (error: any) { showToast(error.message); } };
  const saveSettings = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); const form = new FormData(event.currentTarget);
    const payload: any = { llm_mode: form.get("llm_mode") };
    for (const role of ["strategic", "operational"]) {
      const config: any = { base_url: form.get(`${role}_base_url`), model: form.get(`${role}_model`) };
      const key = form.get(`${role}_api_key`); if (key) config.api_key = key;
      payload[role] = config;
    }
    try { setSettings(await api("/settings", { method: "POST", body: JSON.stringify(payload) })); showToast("Model configuration saved locally."); }
    catch (error: any) { showToast(error.message); }
  };

  const refreshTools = async () => { try { await loadTools(); showToast("Tool registry refreshed."); } catch (error: any) { showToast(error.message); } };
  const toggleTool = async (tool: any, enabled: boolean) => {
    try { await api("/tools/enable", { method: "POST", body: JSON.stringify({ name: tool.name, enabled }) }); await loadTools(); }
    catch (error: any) { showToast(error.message); }
  };

  const navItems = [
    ["chat", "chat", "Intelligence chat"],
    ["tasks", "clipboard", "Assessments"],
    ["tools", "wrench", "Tool registry"],
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Icon name="shield" size={18} /></div>
          <div className="brand-text"><strong>ROOTSTRIKE</strong><span>Offensive security intelligence</span></div>
        </div>
        <button className="new-chat" onClick={newConversation} title="New conversation">
          <Icon name="plus" size={16} /><span>New conversation</span>
        </button>
        <div className="side-label">Workspace</div>
        {navItems.map(([id, icon, label]) => (
          <button
            key={id}
            title={label}
            className={`nav-item ${view === id ? "active" : ""}`}
            onClick={() => { setView(id); if (id === "tasks") loadTasks(); if (id === "tools") loadTools(); }}
          >
            <Icon name={icon} size={17} /><em>{label}</em>{id === "tasks" && <i>{tasks.length}</i>}
          </button>
        ))}
        <div className="side-bottom">
          <div className="connection"><b></b><span>Local controller</span><small>{status}</small></div>
          <button className="settings-link" onClick={openSettings} title="Settings">
            <Icon name="settings" size={17} /><span>Settings</span>
          </button>
          <div className="version">ROOTSTRIKE <span>0.1.0</span></div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="crumb">
            <span>Workspace</span><u>/</u>
            <strong>{view === "chat" ? "Intelligence chat" : view === "tasks" ? "Assessments" : "Tool registry"}</strong>
          </div>
          <div className="top-actions">
            <div className="mode-chip"><Icon name="activity" size={14} /> Strategic + operational</div>
            <button className="avatar" title="Local session">RS</button>
          </div>
        </header>

        {view === "chat" && (
          <section className="view chat-view">
            <div className="messages">
              <div className="messages-inner">
                {messages.length === 0
                  ? <Welcome onPrompt={send} />
                  : messages.map((item, index) => <Message key={index} item={item} onApprove={approve} />)}
                {busy && (
                  <article className="message assistant">
                    <div className="role"><Icon name="shield" size={16} /></div>
                    <div className="message-main"><div className="typing"><i></i><i></i><i></i></div></div>
                  </article>
                )}
                <div ref={messageEnd} />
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
                <button onClick={() => send()} disabled={busy || !prompt.trim()} aria-label="Send message"><Icon name="send" size={18} /></button>
              </div>
              <div className="composer-foot">
                <span><i></i> Conversation is local to this device</span>
                <span>ROOTSTRIKE can make mistakes. Verify security findings.</span>
              </div>
            </div>
          </section>
        )}

        {view === "tasks" && (
          <section className="view panel-view">
            <div className="panel-heading">
              <div>
                <div className="eyebrow">Execution history</div>
                <h1>Assessments</h1>
                <p>Review scope, status, tool activity, and captured evidence.</p>
              </div>
              <button className="outline" onClick={loadTasks}><Icon name="refresh" size={14} /> Refresh</button>
            </div>
            <div className="cards">
              {tasks.length ? tasks.map((task) => (
                <article className="card" key={task.id}>
                  <span className="badge">{task.status}</span>
                  <h3>{task.target}</h3>
                  <p>{task.objective}</p>
                  <p>Task #{task.id}{task.tool_name ? ` · ${task.tool_name} ${task.execution_status || ""}` : ""}</p>
                  {task.parsed_json && <details><summary>Parsed results</summary><pre>{JSON.stringify(JSON.parse(task.parsed_json), null, 2)}</pre></details>}
                  {task.evidence_ids && <p>Evidence: {task.evidence_ids.split(",").map((id: string) => <a key={id} href={`${API}/evidence/${id}`} target="_blank" rel="noreferrer">execution log </a>)}</p>}
                  {task.error && <p>{task.error}</p>}
                </article>
              )) : (
                <article className="card"><h3>No assessments yet</h3><p>Request an authorized assessment in chat to review a proposed task.</p></article>
              )}
            </div>
          </section>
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
                    : <p>Debian/Ubuntu: <code>sudo apt install nmap</code></p>}
                </article>
              ))}
            </div>
          </section>
        )}
      </main>

      {settings && (
        <div className="settings-backdrop" onClick={(event) => { if (event.target === event.currentTarget) setSettings(null); }}>
          <form className="settings-dialog" onSubmit={saveSettings}>
            <div className="dialog-head">
              <div><div className="eyebrow">Model configuration</div><h2>Settings</h2></div>
              <button className="close" type="button" onClick={() => setSettings(null)} aria-label="Close settings"><Icon name="close" size={16} /></button>
            </div>
            <p className="muted">OpenAI-compatible chat completions endpoint. API keys are stored locally in the ROOTSTRIKE database.</p>
            <label>LLM mode
              <select name="llm_mode" defaultValue={settings.llm_mode}>
                <option value="single">Single model</option>
                <option value="hybrid">Hybrid roles</option>
              </select>
            </label>
            <div className="role-grid">
              {["strategic", "operational"].map((role) => (
                <fieldset key={role}>
                  <legend>{role} role</legend>
                  <label>Base URL<input name={`${role}_base_url`} defaultValue={settings[role].base_url} /></label>
                  <label>Model<input name={`${role}_model`} defaultValue={settings[role].model} /></label>
                  <label>API key<input name={`${role}_api_key`} type="password" placeholder="Leave blank to keep saved key" /></label>
                </fieldset>
              ))}
            </div>
            <div className="dialog-actions"><span></span><button className="primary" type="submit">Save settings</button></div>
          </form>
        </div>
      )}

      {toast && <div className="toast show">{toast}</div>}
    </div>
  );
}
