"use client";

import { ReactNode, useRef, useState } from "react";

import { Icon } from "./icons";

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

export function CopyButton({ text, label = "Copy", className = "" }: { text: string; label?: string; className?: string }) {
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
  const [value, setValue] = useState(code);
  const gutter = useRef<HTMLDivElement>(null);
  const lines = value.split("\n");
  const language = lang.trim() || "text";
  const lineCount = Math.max(lines.length, 8);
  return (
    <section className="code-block" data-language={language} aria-label={`${language} code editor`}>
      <div className="code-head">
        <div className="code-file-tab"><span className="code-file-icon">‹›</span><strong>Code editor</strong><span className="code-language">{language}</span></div>
        <CopyButton text={value} label="Copy code" />
      </div>
      <div className="code-editor-surface">
        <div className="code-gutter" ref={gutter} aria-hidden="true">
          {Array.from({ length: lineCount }, (_, index) => <span key={index}>{index + 1}</span>)}
        </div>
        <textarea
          className="code-editor-input"
          aria-label={`Editable ${language} source code`}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onScroll={(event) => { if (gutter.current) gutter.current.scrollTop = event.currentTarget.scrollTop; }}
          onKeyDown={(event) => {
            if (event.key !== "Tab") return;
            event.preventDefault();
            const input = event.currentTarget;
            const start = input.selectionStart;
            const end = input.selectionEnd;
            const updated = `${value.slice(0, start)}  ${value.slice(end)}`;
            setValue(updated);
            requestAnimationFrame(() => input.setSelectionRange(start + 2, start + 2));
          }}
          spellCheck={false}
          autoCapitalize="off"
          autoCorrect="off"
          wrap="off"
          rows={Math.min(Math.max(lines.length, 8), 18)}
        />
      </div>
      <div className="code-editor-foot">Editable source <span>Copy copies your current edits</span></div>
    </section>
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
const FENCE_RE = /^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*$/;
const HEADING_RE = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const TABLE_SEP_RE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const splitRow = (row: string) => row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

export function Markdown({ text }: { text: string }) {
  const normalized = String(text ?? "").replace(/\r\n/g, "\n").replace(/\\(`{3,}|~{3,})/g, "$1");
  const lines = normalized.split("\n");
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
      const marker = fence[1];
      const closeRe = new RegExp(`^ {0,3}${marker[0]}{${marker.length},}\\s*$`);
      while (i < lines.length && !closeRe.test(lines[i])) buf.push(lines[i++]);
      if (i < lines.length) i++;
      blocks.push(<CodeBlock key={key} lang={fence[2]} code={buf.join("\n")} />);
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

