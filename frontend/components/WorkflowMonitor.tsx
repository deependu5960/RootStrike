"use client";

import { memo, PointerEvent, useCallback, useEffect, useMemo, useRef, useState, WheelEvent } from "react";
import { Markdown } from "./Markdown";

const API = "http://127.0.0.1:8765/api";
type WorkflowNode = { id: string; kind: string; label: string; phase: string; status: string; tool_name?: string | null; operation?: string | null; target?: string | null; description?: string; arguments?: Record<string, unknown>; stdout?: string; stderr?: string; result?: unknown; execution_id?: number | null; error?: string | null; started_at?: string | null; finished_at?: string | null };
type WorkflowEvent = { id: number; assessment_id: number; event_type: string; node_id?: string; payload: Record<string, unknown>; created_at: string };
type Workflow = { assessment: { id: number; target: string; objective: string; status: string }; nodes: WorkflowNode[]; edges: { source_id: string; target_id: string; relation: string }[]; events: WorkflowEvent[]; cursor: number };
type Overview = { assessments: Array<Workflow["assessment"] & { nodes: WorkflowNode[] }>; running_count: number; running_operation_count: number; current_phase: string | null; waiting_approval_count: number; failed_count: number; active_count: number };

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API}${path}`);
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`);
  return body as T;
}

const STATUS_LABEL: Record<string, string> = {
  pending: "Pending", blocked: "Blocked", queued: "Queued", running: "Running", completed: "Completed",
  failed: "Failed", waiting_approval: "Awaiting approval", paused: "Paused", cancelled: "Cancelled", interrupted: "Interrupted",
};

function timeLabel(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value.endsWith("Z") ? value : `${value}Z`);
  return Number.isNaN(date.valueOf()) ? value : date.toLocaleString();
}

function ToolGlyph({ tool }: { tool?: string | null }) {
  if (tool === "nmap") return <g className="tool-glyph"><circle cx="0" cy="0" r="7" /><path d="M-10 0h20M0-10v20M-6-6l12 12M6-6-6 6" /></g>;
  if (tool === "httpx") return <g className="tool-glyph"><circle cx="0" cy="0" r="8" /><ellipse cx="0" cy="0" rx="3.5" ry="8" /><path d="M-7 0h14M-5-5c3 2 7 2 10 0M-5 5c3-2 7-2 10 0" /></g>;
  if (tool === "nuclei") return <g className="tool-glyph"><circle cx="0" cy="0" r="2" /><ellipse cx="0" cy="0" rx="9" ry="3.5" /><ellipse cx="0" cy="0" rx="9" ry="3.5" transform="rotate(60)" /><ellipse cx="0" cy="0" rx="9" ry="3.5" transform="rotate(120)" /></g>;
  const initial = (tool || "A").slice(0, 1).toUpperCase();
  return <text className="tool-glyph-text" textAnchor="middle" dominantBaseline="central">{initial}</text>;
}

const WorkflowGraph = memo(function WorkflowGraph({ workflow, selectedId, onSelect, onFocusRef }: { workflow: Workflow; selectedId: string | null; onSelect: (node: WorkflowNode) => void; onFocusRef: React.MutableRefObject<((nodeId?: string) => void) | null> }) {
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const [restoredFor, setRestoredFor] = useState<number | null>(null);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const viewKey = `rootstrike.workflow.view.${workflow.assessment.id}`;
  useEffect(() => {
    setRestoredFor(null);
    try {
      const saved = sessionStorage.getItem(viewKey);
      const state = saved ? JSON.parse(saved) : null;
      setScale(typeof state?.scale === "number" ? state.scale : 1);
      setOffset(state?.offset && typeof state.offset.x === "number" && typeof state.offset.y === "number" ? state.offset : { x: 0, y: 0 });
      setCollapsed(Array.isArray(state?.collapsed) ? state.collapsed : []);
    } catch { setScale(1); setOffset({ x: 0, y: 0 }); setCollapsed([]); }
    setRestoredFor(workflow.assessment.id);
  }, [workflow.assessment.id, viewKey]);
  useEffect(() => {
    if (restoredFor !== workflow.assessment.id) return;
    try { sessionStorage.setItem(viewKey, JSON.stringify({ scale, offset, collapsed })); } catch { /* Session persistence is best effort. */ }
  }, [restoredFor, workflow.assessment.id, viewKey, scale, offset, collapsed]);
  const phases = useMemo(() => {
    const map = new Map<string, WorkflowNode[]>();
    workflow.nodes.forEach((node) => map.set(node.phase || "Assessment", [...(map.get(node.phase || "Assessment") || []), node]));
    return [...map.entries()].map(([name, nodes]) => ({ name, nodes }));
  }, [workflow.nodes]);
  const positions = useMemo(() => {
    const result = new Map<string, { x: number; y: number }>();
    phases.forEach((phase, column) => phase.nodes.forEach((node, row) => result.set(node.id, { x: 34 + column * 218, y: 76 + row * 101 })));
    return result;
  }, [phases]);
  const failedPath = useMemo(() => {
    const affected = new Set(workflow.nodes.filter((node) => node.status === "failed").map((node) => node.id));
    let changed = true;
    while (changed) {
      changed = false;
      workflow.edges.forEach((edge) => { if (affected.has(edge.target_id) && !affected.has(edge.source_id)) { affected.add(edge.source_id); changed = true; } });
    }
    return affected;
  }, [workflow.nodes, workflow.edges]);
  const maxRows = Math.max(1, ...phases.map((phase) => collapsed.includes(phase.name) ? 1 : phase.nodes.length));
  const width = Math.max(700, 68 + phases.length * 218);
  const height = Math.max(250, 88 + maxRows * 101);

  const focusActive = useCallback((nodeId?: string) => {
    const active = workflow.nodes.find((node) => node.id === nodeId) || workflow.nodes.find((node) => node.status === "running") || workflow.nodes.find((node) => node.status === "waiting_approval") || workflow.nodes.find((node) => node.status === "failed");
    if (!active) return;
    const point = positions.get(active.id);
    if (point) { setScale(1); setOffset({ x: width / 2 - point.x - 75, y: height / 2 - point.y - 32 }); onSelect(active); }
  }, [workflow.nodes, positions, width, height, onSelect]);
  useEffect(() => { onFocusRef.current = focusActive; return () => { onFocusRef.current = null; }; }, [focusActive, onFocusRef]);

  const handleWheel = (event: WheelEvent<SVGSVGElement>) => {
    event.preventDefault();
    setScale((value) => Math.max(0.55, Math.min(2.2, value * (event.deltaY < 0 ? 1.1 : 0.9))));
  };
  const startDrag = (event: PointerEvent<SVGSVGElement>) => {
    if ((event.target as Element).closest("[data-node], [data-phase-toggle]")) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX, y: event.clientY, ox: offset.x, oy: offset.y };
  };
  const moveDrag = (event: PointerEvent<SVGSVGElement>) => {
    if (!drag.current) return;
    setOffset({ x: drag.current.ox + event.clientX - drag.current.x, y: drag.current.oy + event.clientY - drag.current.y });
  };

  return <div className="workflow-canvas-wrap">
    <div className="workflow-canvas-tools">
      <button onClick={() => setScale((value) => Math.min(2.2, value * 1.15))} aria-label="Zoom in">＋</button>
      <button onClick={() => setScale((value) => Math.max(0.55, value / 1.15))} aria-label="Zoom out">−</button>
      <button onClick={() => { setScale(1); setOffset({ x: 0, y: 0 }); }} aria-label="Fit canvas">Fit</button>
      <button onClick={() => focusActive()}>Focus active</button>
    </div>
    <svg className="workflow-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Workflow graph for assessment ${workflow.assessment.id}`} onWheel={handleWheel} onPointerDown={startDrag} onPointerMove={moveDrag} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>
      <defs>
        <marker id="workflow-arrow" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0 0 8 4 0 8z" fill="currentColor" /></marker>
      </defs>
      <g transform={`translate(${offset.x} ${offset.y}) scale(${scale})`}>
        {phases.map((phase, column) => {
          const collapsedPhase = collapsed.includes(phase.name);
          const visibleNodes = collapsedPhase ? [] : phase.nodes;
          const groupHeight = collapsedPhase ? 78 : Math.max(96, 88 + phase.nodes.length * 101);
          const phaseStatus = phase.nodes.some((node) => node.status === "running") ? "running" : phase.nodes.some((node) => node.status === "failed") ? "failed" : phase.nodes.some((node) => node.status === "interrupted") ? "interrupted" : phase.nodes.some((node) => node.status === "paused") ? "paused" : phase.nodes.some((node) => node.status === "waiting_approval") ? "waiting_approval" : phase.nodes.some((node) => node.status === "queued") ? "queued" : phase.nodes.every((node) => node.status === "completed") ? "completed" : "pending";
          return <g key={phase.name} className={`phase-group phase-${phaseStatus}`}>
            <rect className="phase-frame" x={18 + column * 218} y={17} width="204" height={groupHeight} rx="15" />
            <text className="phase-title" x={31 + column * 218} y="43">{phase.name}</text>
            <text className="phase-count" x={31 + column * 218} y="59">{phase.nodes.length} {phase.nodes.length === 1 ? "operation" : "operations"}</text>
            <g data-phase-toggle="true" role="button" tabIndex={0} aria-label={`${collapsedPhase ? "Expand" : "Collapse"} ${phase.name}`} onClick={() => setCollapsed((old) => collapsedPhase ? old.filter((item) => item !== phase.name) : [...old, phase.name])} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") setCollapsed((old) => collapsedPhase ? old.filter((item) => item !== phase.name) : [...old, phase.name]); }}>
              <circle className="phase-toggle" cx={198 + column * 218} cy="39" r="9" /><text className="phase-toggle-text" x={198 + column * 218} y="43">{collapsedPhase ? "+" : "−"}</text>
            </g>
            {visibleNodes.map((node) => {
              const point = positions.get(node.id)!;
              return <g key={node.id} data-node="true" className={`workflow-node node-${node.status} ${selectedId === node.id ? "selected" : ""}`} transform={`translate(${point.x} ${point.y})`} role="button" tabIndex={0} aria-label={`${node.label}, ${STATUS_LABEL[node.status] || node.status}`} onClick={() => onSelect(node)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") onSelect(node); }}>
                {node.kind === "approval" ? <polygon className="node-shape" points="14,0 174,0 188,32 174,64 14,64 0,32" /> : <rect className="node-shape" width="188" height="64" rx={node.kind === "tool" ? 16 : 12} />}
                {node.tool_name ? <g transform="translate(21 22)"><circle className="tool-glyph-halo" r="13" /><ToolGlyph tool={node.tool_name} /></g> : <circle className="node-status-dot" cx="20" cy="21" r="5" />}
                <text className="node-label" x="43" y="24">{node.label.length > 18 ? `${node.label.slice(0, 17)}…` : node.label}</text>
                <text className="node-status" x="43" y="43">{STATUS_LABEL[node.status] || node.status}</text>
                <text className="node-op" x="13" y="82">{node.operation ? `${node.operation.slice(0, 25)}${node.operation.length > 25 ? "…" : ""}` : node.target || ""}</text>
              </g>;
            })}
          </g>;
        })}
        {workflow.edges.map((edge) => {
          const source = positions.get(edge.source_id); const target = positions.get(edge.target_id);
          const sourceNode = workflow.nodes.find((node) => node.id === edge.source_id); const targetNode = workflow.nodes.find((node) => node.id === edge.target_id);
          if (!source || !target || collapsed.includes(sourceNode?.phase || "") || collapsed.includes(targetNode?.phase || "")) return null;
          const x1 = source.x + 188; const y1 = source.y + 32; const x2 = target.x; const y2 = target.y + 32;
          const active = targetNode?.status === "running";
          const completedPath = sourceNode?.status === "completed" && targetNode?.status === "completed";
          return <path key={`${edge.source_id}-${edge.target_id}-${edge.relation}`} className={`workflow-edge ${active ? "flowing" : ""} ${failedPath.has(edge.source_id) && failedPath.has(edge.target_id) ? "failed-path" : ""} ${completedPath ? "completed-path" : ""}`} d={`M ${x1} ${y1} C ${x1 + 28} ${y1}, ${x2 - 28} ${y2}, ${x2} ${y2}`} markerEnd="url(#workflow-arrow)" />;
        })}
      </g>
    </svg>
    {!workflow.nodes.length && <div className="workflow-empty">No backend workflow nodes have been recorded for this assessment.</div>}
  </div>;
});

function MiniWorkflow({ nodes }: { nodes: WorkflowNode[] }) {
  const visible = nodes.slice(0, 7);
  return <svg className="workflow-mini" viewBox={`0 0 ${Math.max(100, visible.length * 30)} 34`} aria-hidden="true">
    {visible.map((node, index) => <g key={node.id} transform={`translate(${8 + index * 30} 17)`} className={`mini-${node.status}`}>
      {index > 0 && <path d="M-24 0H-8" />}
      <circle r="6" /><circle className="mini-core" r="2" />
    </g>)}
  </svg>;
}

export default function WorkflowMonitor() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [workflow, setWorkflow] = useState<Workflow | null>(null);
  const [toolCatalog, setToolCatalog] = useState<Array<{ name: string; description: string; executable?: string; version?: string; risk?: string; installed: boolean; enabled: boolean }>>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [nodeId, setNodeId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const focusRef = useRef<((nodeId?: string) => void) | null>(null);
  const refreshTimer = useRef<number | undefined>(undefined);

  const loadOverview = useCallback(async () => {
    const data = await getJson<Overview>("/workflow/overview");
    setOverview(data);
    setSelectedId((old) => {
      const stored = typeof window === "undefined" ? null : Number(window.sessionStorage.getItem("rootstrike.workflow.selected"));
      if (old && data.assessments.some((assessment) => assessment.id === old)) return old;
      if (stored && data.assessments.some((assessment) => assessment.id === stored)) return stored;
      return data.assessments[0]?.id ?? null;
    });
  }, []);
  const loadWorkflow = useCallback(async (id: number) => {
    const data = await getJson<Workflow>(`/assessments/${id}/workflow`);
    setWorkflow(data);
    let savedNode: string | null = null;
    try { savedNode = window.sessionStorage.getItem(`rootstrike.workflow.node.${id}`); } catch { /* Session persistence is best effort. */ }
    setNodeId((old) => savedNode && data.nodes.some((node) => node.id === savedNode) ? savedNode : data.nodes.some((node) => node.id === old) ? old : data.nodes.find((node) => node.status === "running")?.id || data.nodes[0]?.id || null);
  }, []);

  useEffect(() => {
    loadOverview().catch((reason) => setError(reason.message));
    getJson<typeof toolCatalog>("/tools").then(setToolCatalog).catch(() => undefined);
  }, [loadOverview]);
  useEffect(() => {
    if (!selectedId) { setWorkflow(null); return; }
    window.sessionStorage.setItem("rootstrike.workflow.selected", String(selectedId));
    loadWorkflow(selectedId).catch((reason) => setError(reason.message));
  }, [selectedId, loadWorkflow]);

  useEffect(() => {
    if (!selectedId || !workflow || workflow.assessment.id !== selectedId) return;
    const source = new EventSource(`${API}/events/stream?assessment_id=${selectedId}&after_id=${workflow.cursor}`);
    const types = ["assessment_created", "target_validated", "planning_started", "planning_completed", "phase_created", "step_created", "step_blocked", "dependency_created", "tool_selected", "execution_queued", "execution_started", "execution_output", "execution_completed", "execution_failed", "execution_cancelled", "execution_interrupted", "results_parsed", "result_analyzed", "plan_updated", "finding_created", "evidence_saved", "approval_required", "assessment_paused", "assessment_resumed", "assessment_cancelled", "assessment_completed", "workflow_recovered"];
    const onEvent = (event: Event) => {
      const message = event as MessageEvent<string>;
      try {
        const item = JSON.parse(message.data) as WorkflowEvent;
        setWorkflow((old) => old && old.assessment.id === selectedId ? { ...old, cursor: Math.max(old.cursor, item.id), events: [...old.events.filter((entry) => entry.id !== item.id), item].slice(-500) } : old);
        window.clearTimeout(refreshTimer.current);
        refreshTimer.current = window.setTimeout(() => { loadWorkflow(selectedId).catch(() => undefined); loadOverview().catch(() => undefined); }, 180);
      } catch { /* Ignore malformed frames; the next snapshot is authoritative. */ }
    };
    types.forEach((type) => source.addEventListener(type, onEvent));
    source.onerror = () => setError("Workflow event stream reconnecting; the snapshot will resync automatically.");
    source.onopen = () => setError("");
    return () => { source.close(); window.clearTimeout(refreshTimer.current); };
  }, [selectedId, workflow?.cursor, loadWorkflow, loadOverview]);

  useEffect(() => {
    if (selectedId && nodeId) { try { window.sessionStorage.setItem(`rootstrike.workflow.node.${selectedId}`, nodeId); } catch { /* Session persistence is best effort. */ } }
  }, [selectedId, nodeId]);

  const selectedNode = workflow?.nodes.find((node) => node.id === nodeId) || null;
  const selectedTool = selectedNode?.tool_name ? toolCatalog.find((tool) => tool.name === selectedNode.tool_name) : null;
  const focusNode = (node: WorkflowNode) => setNodeId(node.id);
  const recentEvents = workflow?.events.slice().reverse() || [];
  const focusEvent = (event: WorkflowEvent) => {
    if (event.node_id) { setNodeId(event.node_id); window.requestAnimationFrame(() => focusRef.current?.(event.node_id)); }
  };

  return <section className="view workflow-view">
    <header className="workflow-heading">
      <div><div className="eyebrow">Live execution topology</div><h1>Assessment monitor</h1><p>Workflow state and activity are loaded from the local controller.</p></div>
      <div className="workflow-counters" aria-label="Assessment counts">
        <div><b>{overview?.running_operation_count ?? 0}</b><span>Active ops</span></div><div><b>{overview?.waiting_approval_count ?? 0}</b><span>Approval</span></div><div><b>{overview?.failed_count ?? 0}</b><span>Failed</span></div><div className="phase-counter"><b>{overview?.current_phase || "—"}</b><span>Current phase</span></div>
      </div>
    </header>
    {error && <div className="workflow-notice">{error}</div>}
    <div className="workflow-layout">
      <aside className="workflow-overview" aria-label="Assessment overview">
        <div className="workflow-section-label">ASSESSMENTS · {overview?.assessments.length ?? 0}</div>
        {overview?.assessments.map((assessment) => <button className={`assessment-lane ${selectedId === assessment.id ? "is-selected" : ""}`} key={assessment.id} onClick={() => { setSelectedId(assessment.id); setNodeId(null); }}>
          <span className={`lane-status status-${assessment.status}`} />
          <span className="lane-copy"><b>#{assessment.id} · {assessment.target}</b><small>{STATUS_LABEL[assessment.status] || assessment.status}</small></span>
          <MiniWorkflow nodes={assessment.nodes} />
        </button>)}
        {!overview?.assessments.length && <div className="workflow-empty-side">No assessments recorded yet. Request a scoped assessment in chat.</div>}
      </aside>
      <div className="workflow-detail">
        {workflow ? <>
          <div className="workflow-assessment-title"><div><span>ASSESSMENT {workflow.assessment.id}</span><h2>{workflow.assessment.target}</h2><p>{workflow.assessment.objective}</p></div><strong className={`status-pill status-${workflow.assessment.status}`}>{STATUS_LABEL[workflow.assessment.status] || workflow.assessment.status}</strong></div>
          <div className="workflow-main-grid">
            <div className="workflow-graph-column"><WorkflowGraph workflow={workflow} selectedId={nodeId} onSelect={focusNode} onFocusRef={focusRef} />
              <div className="workflow-legend"><span><i className="legend-dot running" />Running</span><span><i className="legend-dot completed" />Completed</span><span><i className="legend-dot waiting" />Approval required</span><span><i className="legend-dot failed" />Failed</span><span><i className="legend-dot pending" />Pending / blocked</span></div>
            </div>
            <aside className="workflow-inspector">
              <div className="workflow-section-label">NODE INSPECTOR</div>
              {selectedNode ? <>
                <div className="inspector-kind">{selectedNode.kind}{selectedNode.tool_name ? ` · ${selectedNode.tool_name}` : ""}</div>
                <h3>{selectedNode.label}</h3><span className={`status-pill status-${selectedNode.status}`}>{STATUS_LABEL[selectedNode.status] || selectedNode.status}</span>
                <p>{selectedNode.description || selectedNode.operation || "Backend workflow node."}</p>
                <dl><dt>Phase</dt><dd>{selectedNode.phase}</dd><dt>Target</dt><dd>{selectedNode.target || "—"}</dd>{selectedNode.execution_id && <><dt>Execution</dt><dd>#{selectedNode.execution_id}</dd></>}<dt>Started</dt><dd>{timeLabel(selectedNode.started_at)}</dd><dt>Finished</dt><dd>{timeLabel(selectedNode.finished_at)}</dd>{selectedTool && <><dt>Tool status</dt><dd>{selectedTool.installed ? (selectedTool.enabled ? "Installed · enabled" : "Installed · disabled") : "Not installed"}</dd><dt>Version</dt><dd>{selectedTool.version || "Unknown"}</dd><dt>Executable</dt><dd>{selectedTool.executable || "—"}</dd><dt>Risk</dt><dd>{selectedTool.risk || "—"}</dd></>}</dl>
                <div className="workflow-related"><b>Connections</b>{workflow.edges.filter((edge) => edge.source_id === selectedNode.id || edge.target_id === selectedNode.id).map((edge) => { const otherId = edge.source_id === selectedNode.id ? edge.target_id : edge.source_id; const other = workflow.nodes.find((node) => node.id === otherId); return <button key={`${edge.source_id}-${edge.target_id}`} onClick={() => other && setNodeId(other.id)}><span>{edge.source_id === selectedNode.id ? "to" : "from"} · {edge.relation}</span><strong>{other?.label || otherId}</strong></button>; })}</div>
                {selectedNode.arguments && <details open><summary>Validated arguments</summary><pre>{JSON.stringify(selectedNode.arguments, null, 2)}</pre></details>}
                {selectedNode.error && <details open><summary>Failure</summary><pre>{selectedNode.error}</pre></details>}
                {selectedNode.stdout && <details><summary>Standard output</summary><pre>{selectedNode.stdout}</pre></details>}
                {selectedNode.stderr && <details><summary>Standard error</summary><pre>{selectedNode.stderr}</pre></details>}
                {selectedNode.kind === "completion" && (selectedNode.result as any)?.content && <details open><summary>Final report</summary><Markdown text={(selectedNode.result as any).content} /><a className="workflow-evidence-link" href={`${API}/assessments/${workflow.assessment.id}/report`} target="_blank" rel="noreferrer">Download Markdown report</a></details>}
                {selectedNode.result !== undefined && selectedNode.kind !== "completion" && <details><summary>Parsed output</summary><pre>{JSON.stringify(selectedNode.result, null, 2)}</pre></details>}
                {(selectedNode.result as any)?.evidence_id && <a className="workflow-evidence-link" href={`${API}/evidence/${(selectedNode.result as any).evidence_id}`} target="_blank" rel="noreferrer">Open saved execution evidence</a>}
              </> : <p>Select a node in the SVG map to inspect its recorded details.</p>}
            </aside>
          </div>
          <section className="workflow-activity"><div className="workflow-section-label">BACKEND ACTIVITY · {recentEvents.length}</div>
            {recentEvents.length ? recentEvents.map((event) => <button className="activity-event" key={event.id} onClick={() => focusEvent(event)}><span className="activity-marker" /><time>{timeLabel(event.created_at)}</time><b>{event.event_type.replaceAll("_", " ")}</b><small>{event.node_id || `Assessment ${event.assessment_id}`}</small></button>) : <p className="workflow-empty-side">No backend activity events have been recorded.</p>}
          </section>
        </> : <div className="workflow-no-selection">Select an assessment in the overview to open its execution graph.</div>}
      </div>
    </div>
  </section>;
}
