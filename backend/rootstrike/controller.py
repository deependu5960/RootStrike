from __future__ import annotations
import json
import os
import queue
import subprocess
import threading
import time
from datetime import datetime, timezone
from .providers import chat, stream_chat, ProviderError
from .routing import route
from .tools import manager

SYSTEM = "You are ROOTSTRIKE, a careful cybersecurity assistant. Distinguish education from action. Never claim tools were run unless execution records prove it. Only discuss authorized security work. Explain uncertainty and evidence."

class Controller:
    def __init__(self, db):
        self.db = db
        self.processes: dict[int, subprocess.Popen] = {}
        self.cancel_requested: set[int] = set()
        self.chat_streams: set[str] = set()
        self.cancelled_chat_streams: set[str] = set()
        self.lock = threading.Lock()
        self.db_lock = threading.RLock()
        manager.refresh(db)
        self.get_settings()  # migrate provider model IDs from prior versions
        self._recover_interrupted_executions()

    def _recover_interrupted_executions(self):
        """Mark orphaned local processes honestly when the desktop backend restarts."""
        rows = self.db.query("SELECT e.id,e.task_id,t.assessment_id FROM executions e JOIN tasks t ON t.id=e.task_id WHERE e.status IN ('queued','running')")
        for row in rows:
            self.db.conn.execute("UPDATE executions SET status='interrupted',finished_at=CURRENT_TIMESTAMP,error='Backend restarted before this execution completed' WHERE id=?", (row["id"],))
            self.db.conn.execute("UPDATE tasks SET status='interrupted',updated_at=CURRENT_TIMESTAMP WHERE id=?", (row["task_id"],))
            self.db.conn.execute("UPDATE assessments SET status='interrupted',updated_at=CURRENT_TIMESTAMP WHERE id=?", (row["assessment_id"],))
            self.db.conn.commit()
            step_node = f"assessment:{row['assessment_id']}:step:1"
            if self.db.one("SELECT id FROM workflow_nodes WHERE id=?", (step_node,)):
                self._set_workflow_node(step_node, "interrupted", finished_at=datetime.now(timezone.utc).isoformat(), error="Backend restarted before this execution completed")
                self._set_workflow_node(f"assessment:{row['assessment_id']}:root", "interrupted", finished_at=datetime.now(timezone.utc).isoformat())
            self._workflow_event(row["assessment_id"], "execution_interrupted", step_node, {"execution_id": row["id"], "reason": "backend_restart"})

    def conversation(self):
        row = self.db.one("SELECT id FROM conversations ORDER BY id DESC LIMIT 1")
        if not row:
            cur = self.db.conn.execute("INSERT INTO conversations(title) VALUES('ROOTSTRIKE conversation')")
            self.db.conn.commit()
            return cur.lastrowid
        return row["id"]

    def new_conversation(self):
        cur = self.db.conn.execute("INSERT INTO conversations(title) VALUES('ROOTSTRIKE conversation')")
        self.db.conn.commit()
        return cur.lastrowid

    def respond(self, text):
        conversation = self.conversation()
        self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'chat')", (conversation,"user",text))
        active = self.db.one("SELECT id,target,objective,status FROM assessments WHERE status IN ('pending','awaiting_approval','running') ORDER BY id DESC LIMIT 1")
        decision = route(text, bool(active))
        kind = "task" if decision["intent"] == "task_followup" else "chat"
        if decision["intent"] == "task_status":
            tasks = self.db.query("SELECT id,objective,target,status,created_at FROM assessments ORDER BY id DESC LIMIT 10")
            answer = json.dumps(tasks, indent=2) if tasks else "There are no assessment tasks yet."
        elif decision["intent"] in ("task_request", "clarification_required"):
            if not decision["target"]:
                answer = "What single hostname or IP address is in scope? Please confirm you are authorized to assess it."
            else:
                target = decision["target"]
                try:
                    manager.adapter("nmap").build({"target": target, "ports": "1-1024"}, "nmap")
                except ValueError as exc:
                    answer = f"That target is not a valid single-host scope: {exc}"
                    self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'error')", (conversation,"assistant",answer))
                    self.db.conn.commit()
                    return {"intent":"clarification_required","answer":answer,"error":True,"conversation_id":conversation}
                plan, plan_source = self._assessment_plan(text, target)
                # URL path/scheme are intentionally excluded from current single-host scope.
                cur = self.db.conn.execute("INSERT INTO assessments(conversation_id,objective,target,status,plan_json) VALUES(?,?,?,?,?)", (conversation,text,target,"awaiting_approval",json.dumps(plan)))
                assessment = cur.lastrowid
                task_cur = self.db.conn.execute("INSERT INTO tasks(assessment_id,objective,status) VALUES(?,?,?)", (assessment,text,"awaiting_approval"))
                task_id = task_cur.lastrowid
                self.db.conn.commit()
                self._initialize_workflow(assessment, target, plan, plan_source)
                answer = f"Assessment {assessment} is prepared for **{target}**. {plan_source} Proposed steps: " + "; ".join(f"{s['tool']}: {s['objective']}" for s in plan) + " Confirm authorization and review the scope. After approval, later web-discovery and template-check steps are added only when actual results justify them, and remain on this approved host."
                self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'task')", (conversation,"assistant",answer))
                self.db.conn.commit()
                return {"intent":decision["intent"],"answer":answer,"assessment_id":assessment,"task_id":task_id,"requires_approval":True,"conversation_id":conversation}
        elif decision["intent"] in ("task_followup",) and active:
            answer = f"The current assessment is {active['status']} for {active['target']}. " + self._latest_results(active["id"])
        else:
            try:
                answer = self._llm_reply(text, conversation, "operational")
                kind = "chat"
            except ProviderError as exc:
                # Keep a complete local conversation and explain what the user
                # needs to configure instead of leaving an unanswered prompt.
                answer = str(exc)
                kind = "error"
        self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,?)", (conversation,"assistant",answer,kind))
        self.db.conn.commit()
        return {"intent":decision["intent"],"answer":answer,"error":kind == "error","conversation_id":conversation}

    def stream_response(self, text, stream_id=None):
        """Yield SSE-ready events while persisting a real LangChain token stream."""
        stream_id = stream_id or f"chat-{time.time_ns()}"
        conversation = self.conversation()
        active = self.db.one("SELECT id FROM assessments WHERE status IN ('pending','awaiting_approval','running') ORDER BY id DESC LIMIT 1")
        decision = route(text, bool(active))
        if decision["intent"] not in ("normal_chat", "cybersecurity_question"):
            result = self.respond(text)
            yield {"event": "message_start", "data": {"conversation_id": result.get("conversation_id"), "stream_id": stream_id}}
            yield {"event": "content_delta", "data": {"text": result["answer"]}}
            yield {"event": "message_complete", "data": result}
            return

        self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'chat')", (conversation, "user", text))
        history = self.db.query("SELECT role,content FROM messages WHERE conversation_id=? AND kind!='error' ORDER BY id DESC LIMIT 12", (conversation,))[::-1]
        mode = self.db.setting("llm_mode", "single")
        role = "operational" if mode == "hybrid" else "strategic"
        config = {"provider": "deepseek", "model": "deepseek-chat", **self.db.setting(f"llm_{role}", {})}
        messages = [{"role": "system", "content": SYSTEM}] + history
        self.db.conn.commit()
        with self.lock:
            self.chat_streams.add(stream_id)
        yield {"event": "message_start", "data": {"conversation_id": conversation, "stream_id": stream_id}}

        answer_parts = []
        failed = False
        try:
            if stream_id in self.cancelled_chat_streams:
                yield {"event": "stream_cancelled", "data": {"stream_id": stream_id, "partial": ""}}
                return
            for fragment in stream_chat(config, messages):
                if stream_id in self.cancelled_chat_streams:
                    answer = "".join(answer_parts)
                    if answer:
                        self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'interrupted')", (conversation, "assistant", answer))
                        self.db.conn.commit()
                    yield {"event": "stream_cancelled", "data": {"stream_id": stream_id, "partial": answer}}
                    return
                answer_parts.append(fragment)
                yield {"event": "content_delta", "data": {"text": fragment}}
            if stream_id in self.cancelled_chat_streams:
                answer = "".join(answer_parts)
                if answer:
                    self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'interrupted')", (conversation, "assistant", answer))
                    self.db.conn.commit()
                yield {"event": "stream_cancelled", "data": {"stream_id": stream_id, "partial": answer}}
                return
            answer = "".join(answer_parts)
            if not answer.strip():
                raise ProviderError("The selected model returned an empty response.")
            self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'chat')", (conversation, "assistant", answer))
            self.db.conn.commit()
            yield {"event": "message_complete", "data": {"conversation_id": conversation}}
        except GeneratorExit:
            answer = "".join(answer_parts)
            if answer:
                self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'interrupted')", (conversation, "assistant", answer))
                self.db.conn.commit()
            raise
        except ProviderError as exc:
            failed = True
            error = str(exc)
            answer = "".join(answer_parts)
            if not answer:
                self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'error')", (conversation, "assistant", error))
                self.db.conn.commit()
            yield {"event": "provider_error", "data": {"message": error, "partial": answer}}
        finally:
            with self.lock:
                self.chat_streams.discard(stream_id)
                self.cancelled_chat_streams.discard(stream_id)
            if failed and answer_parts:
                # Keep partial provider output in history even when a later chunk fails.
                self.db.conn.execute("INSERT INTO messages(conversation_id,role,content,kind) VALUES(?,?,?,'chat')", (conversation, "assistant", "".join(answer_parts)))
                self.db.conn.commit()

    def cancel_chat_stream(self, stream_id):
        with self.lock:
            if stream_id not in self.chat_streams:
                raise ValueError("Chat response is no longer running.")
            self.cancelled_chat_streams.add(stream_id)
        return {"stream_id": stream_id, "status": "cancellation_requested"}

    def _workflow_event(self, assessment_id, event_type, node_id=None, payload=None):
        with self.db_lock:
            cur = self.db.conn.execute(
                "INSERT INTO workflow_events(assessment_id,event_type,node_id,payload_json) VALUES(?,?,?,?)",
                (assessment_id, event_type, node_id, json.dumps(payload or {})),
            )
            self.db.conn.commit()
            return cur.lastrowid

    def _set_workflow_node(self, node_id, status=None, **fields):
        allowed = {"started_at", "finished_at", "result_json", "stdout", "stderr", "execution_id", "error", "description"}
        assignments, values = [], []
        if status is not None:
            assignments.append("status=?")
            values.append(status)
        for key, value in fields.items():
            if key in allowed:
                assignments.append(f"{key}=?")
                values.append(json.dumps(value) if key == "result_json" and value is not None else value)
        if assignments:
            with self.db_lock:
                self.db.conn.execute(f"UPDATE workflow_nodes SET {', '.join(assignments)} WHERE id=?", (*values, node_id))
                self.db.conn.commit()

    def _append_workflow_output(self, node_id, channel, text):
        if channel not in ("stdout", "stderr"):
            return
        with self.db_lock:
            self.db.conn.execute(f"UPDATE workflow_nodes SET {channel}=COALESCE({channel},'') || ? WHERE id=?", (text, node_id))
            self.db.conn.commit()

    def _initialize_workflow(self, assessment_id, target, plan, plan_source, recovered=False):
        """Persist only the target, planning, approval, and operations actually created."""
        root = f"assessment:{assessment_id}:root"
        target_id = f"assessment:{assessment_id}:target"
        plan_id = f"assessment:{assessment_id}:plan"
        approval_id = f"assessment:{assessment_id}:approval"
        nodes = [
            (root, "assessment", f"Assessment {assessment_id}", "Assessment", "awaiting_approval", None, None, target, "Approved scope is waiting for user approval."),
            (target_id, "phase", "Target validated", "Target validation", "completed", None, "Single-host scope check", target, "Target was extracted and constrained to one host."),
            (plan_id, "phase", "Plan generated", "Strategic planning", "completed", None, "Assessment plan", target, plan_source),
            (approval_id, "approval", "User approval", "Approval", "waiting_approval", None, "Approve assessment", target, "Execution is blocked until the user approves this assessment."),
        ]
        with self.db_lock:
            for node_id, kind, label, phase, status, tool_name, operation, node_target, description in nodes:
                self.db.conn.execute(
                    "INSERT OR REPLACE INTO workflow_nodes(id,assessment_id,kind,label,phase,status,tool_name,operation,target,description) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (node_id, assessment_id, kind, label, phase, status, tool_name, operation, node_target, description),
                )
            edges = [(root, target_id), (target_id, plan_id), (plan_id, approval_id)]
            previous = approval_id
            for index, step in enumerate(plan):
                node_id = f"assessment:{assessment_id}:step:{index + 1}"
                tool_name = step["tool"]
                phase = step.get("phase") or ("Reconnaissance" if tool_name == "nmap" else "Tool execution")
                self.db.conn.execute(
                    "INSERT OR REPLACE INTO workflow_nodes(id,assessment_id,kind,label,phase,status,tool_name,operation,target,description,arguments_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (node_id, assessment_id, "tool", tool_name, phase, "blocked", tool_name, step.get("objective", "Tool operation"), target, step.get("objective", "Planned operation"), json.dumps(step.get("arguments", {}))),
                )
                edges.append((previous, node_id))
                previous = node_id
            for source, destination in edges:
                self.db.conn.execute("INSERT OR IGNORE INTO workflow_edges(assessment_id,source_id,target_id,relation) VALUES(?,?,?,'depends_on')", (assessment_id, source, destination))
            self.db.conn.commit()
        if recovered:
            self._workflow_event(assessment_id, "workflow_recovered", root, {"source": "persisted assessment plan and execution records"})
        else:
            self._workflow_event(assessment_id, "assessment_created", root, {"target": target})
            self._workflow_event(assessment_id, "target_validated", target_id, {"target": target})
            self._workflow_event(assessment_id, "planning_completed", plan_id, {"step_count": len(plan), "source": plan_source})
            self._workflow_event(assessment_id, "approval_required", approval_id, {})
            for phase in dict.fromkeys(step.get("phase", "Reconnaissance") for step in plan):
                first_step = next(index for index, step in enumerate(plan) if step.get("phase", "Reconnaissance") == phase)
                self._workflow_event(assessment_id, "phase_created", f"assessment:{assessment_id}:step:{first_step + 1}", {"phase": phase})
            for source, destination in edges:
                self._workflow_event(assessment_id, "dependency_created", destination, {"source_id": source, "target_id": destination, "relation": "depends_on"})
            for index, step in enumerate(plan):
                self._workflow_event(assessment_id, "step_created", f"assessment:{assessment_id}:step:{index + 1}", {"tool": step["tool"], "operation": step.get("objective", "")})

    def workflow_snapshot(self, assessment_id):
        assessment = self.db.one("SELECT id,target,objective,status,created_at,updated_at FROM assessments WHERE id=?", (assessment_id,))
        if not assessment:
            raise ValueError("Assessment not found")
        if not self.db.one("SELECT id FROM workflow_nodes WHERE assessment_id=? LIMIT 1", (assessment_id,)):
            record = self.db.one("SELECT plan_json FROM assessments WHERE id=?", (assessment_id,))
            try:
                plan = json.loads(record["plan_json"])
            except (TypeError, json.JSONDecodeError):
                plan = []
            self._initialize_workflow(assessment_id, assessment["target"], plan, "Recovered from the saved assessment plan.", recovered=True)
            execution = self.db.one("SELECT e.* FROM executions e JOIN tasks t ON t.id=e.task_id WHERE t.assessment_id=? ORDER BY e.id DESC LIMIT 1", (assessment_id,))
            if execution and plan:
                node_id = f"assessment:{assessment_id}:step:1"
                self._set_workflow_node(f"assessment:{assessment_id}:approval", "completed", finished_at=execution.get("started_at"))
                self._set_workflow_node(node_id, execution["status"], started_at=execution.get("started_at"), finished_at=execution.get("finished_at"), execution_id=execution["id"], stdout=execution.get("stdout"), stderr=execution.get("stderr"), result_json=json.loads(execution["parsed_json"]) if execution.get("parsed_json") else None, error=execution.get("error"))
                self._set_workflow_node(f"assessment:{assessment_id}:root", assessment["status"], finished_at=assessment.get("updated_at"))
        nodes = self.db.query("SELECT * FROM workflow_nodes WHERE assessment_id=? ORDER BY rowid", (assessment_id,))
        edges = self.db.query("SELECT source_id,target_id,relation FROM workflow_edges WHERE assessment_id=? ORDER BY id", (assessment_id,))
        events = self.db.query("SELECT * FROM workflow_events WHERE assessment_id=? ORDER BY id DESC LIMIT 200", (assessment_id,))[::-1]
        for event in events:
            event["payload"] = json.loads(event.pop("payload_json"))
        cursor = self.db.one("SELECT COALESCE(MAX(id),0) AS id FROM workflow_events WHERE assessment_id=?", (assessment_id,))["id"]
        for node in nodes:
            if node.get("arguments_json"):
                node["arguments"] = json.loads(node.pop("arguments_json"))
            else:
                node.pop("arguments_json", None)
            if node.get("result_json"):
                node["result"] = json.loads(node.pop("result_json"))
            else:
                node.pop("result_json", None)
        return {"assessment": assessment, "nodes": nodes, "edges": edges, "events": events, "cursor": cursor}

    def workflow_events(self, assessment_id=None, after_id=0, limit=200):
        if assessment_id is None:
            rows = self.db.query("SELECT * FROM workflow_events WHERE id>? ORDER BY id LIMIT ?", (after_id, limit))
        else:
            rows = self.db.query("SELECT * FROM workflow_events WHERE assessment_id=? AND id>? ORDER BY id LIMIT ?", (assessment_id, after_id, limit))
        for row in rows:
            row["payload"] = json.loads(row.pop("payload_json"))
        return rows

    def workflow_overview(self):
        assessments = self.db.query("SELECT id,target,objective,status,created_at,updated_at FROM assessments ORDER BY id DESC")
        active = {"running", "awaiting_approval", "pending"}
        running_operations = 0
        current_phase = None
        for assessment in assessments:
            assessment["nodes"] = self.db.query("SELECT id,kind,label,phase,status,tool_name,operation,target,error FROM workflow_nodes WHERE assessment_id=? ORDER BY rowid", (assessment["id"],))
            running_nodes = [node for node in assessment["nodes"] if node["kind"] == "tool" and node["status"] == "running"]
            running_operations += len(running_nodes)
            if running_nodes and current_phase is None:
                current_phase = running_nodes[0]["phase"]
        return {"assessments": assessments, "running_count": sum(item["status"] == "running" for item in assessments), "running_operation_count": running_operations, "current_phase": current_phase, "waiting_approval_count": sum(item["status"] == "awaiting_approval" for item in assessments), "failed_count": sum(item["status"] == "failed" for item in assessments), "active_count": sum(item["status"] in active for item in assessments)}

    def _llm_reply(self, text, conversation, role):
        mode = self.db.setting("llm_mode", "single")
        key = "operational" if mode == "hybrid" else "strategic"
        config = {"provider": "deepseek", "model": "deepseek-chat", **self.db.setting(f"llm_{key}", {})}
        history = self.db.query("SELECT role,content FROM messages WHERE conversation_id=? AND kind!='error' ORDER BY id DESC LIMIT 12", (conversation,))[::-1]
        messages = [{"role":"system","content":SYSTEM}] + [{"role":x["role"],"content":x["content"]} for x in history]
        return chat(config, messages)

    def _assessment_plan(self, objective, target):
        baseline = [{"tool":"nmap","phase":"Reconnaissance","arguments":{"target":target,"ports":"1-1024"},"objective":"Discover services on the single approved host"}]
        config = self.db.setting("llm_strategic", {})
        if not (config.get("api_key") and config.get("provider") and config.get("model")):
            return baseline, "Fixed local baseline; configure a Strategic model for LLM planning."
        available = [x["name"] for x in manager.refresh(self.db) if x["installed"] and x["enabled"]]
        prompt = ("Create a bounded JSON plan. Available tools: " + json.dumps(available)
                  + ". Return only {\"steps\":[{\"tool\":\"nmap\",\"phase\":\"...\",\"arguments\":{\"target\":\"...\",\"ports\":\"...\"},\"objective\":\"...\"}]}. "
                  + "Use exactly one step, only available tools, and exactly the supplied target. No exploit, script, or shell arguments. Target: "
                  + target + " Objective: " + objective)
        try:
            raw = chat(config, [{"role":"system","content":"Plan authorized, scoped security assessments. Output only valid JSON."},{"role":"user","content":prompt}])
            steps = json.loads(raw).get("steps")
            if not isinstance(steps,list) or len(steps) != 1: raise ValueError("invalid step count")
            validated=[]
            for step in steps:
                if not isinstance(step,dict) or step.get("tool") != "nmap" or "nmap" not in available: raise ValueError("tool is not registered and enabled")
                args=step.get("arguments",{})
                if not isinstance(args,dict) or args.get("target") != target: raise ValueError("target escaped scope")
                if set(args)-{"target","ports"}: raise ValueError("unexpected tool arguments")
                manager.adapter("nmap").build({"target":target,"ports":args.get("ports","1-1024")},"nmap")
                validated.append({"tool":"nmap","phase":str(step.get("phase") or "Reconnaissance")[:80],"arguments":{"target":target,"ports":args.get("ports","1-1024")},"objective":str(step.get("objective","Service discovery"))[:300]})
            return validated, "Strategic model plan validated against the registry and target scope."
        except Exception as exc:
            return baseline, f"Strategic planning unavailable or invalid ({exc}); using the fixed local baseline."

    def _operational_tool_call(self, objective, scope, args, executable):
        mode = self.db.setting("llm_mode", "single")
        role = "operational" if mode == "hybrid" else "strategic"
        config = self.db.setting(f"llm_{role}", {})
        if not (config.get("api_key") and config.get("provider") and config.get("model")):
            return "nmap", args
        schema = manager.adapter("nmap").schema
        prompt = ("Select one registered tool and produce JSON arguments matching its schema. Available: nmap. "
                  + "Return only {\"tool\":\"nmap\",\"arguments\":{\"target\":\"...\",\"ports\":\"...\"}}. "
                  + "The target must remain exactly " + scope + ". Do not add command options. Schema: " + json.dumps(schema)
                  + " Objective: " + objective)
        raw = chat(config, [{"role":"system","content":"You select registered tools. Output only validated JSON. Never widen target scope."},{"role":"user","content":prompt}])
        call = json.loads(raw)
        if not isinstance(call,dict) or call.get("tool") != "nmap": raise ValueError("Operational model selected an unregistered tool.")
        generated = call.get("arguments")
        if not isinstance(generated,dict) or set(generated)-{"target","ports"}: raise ValueError("Operational model arguments do not match the registered schema.")
        if generated.get("target") != scope: raise ValueError("Operational model arguments escaped the approved target scope.")
        manager.adapter("nmap").build(generated,executable)
        return "nmap", generated

    def _latest_results(self, assessment_id):
        row = self.db.one("SELECT e.status,e.parsed_json,e.error FROM executions e JOIN tasks t ON t.id=e.task_id WHERE t.assessment_id=? ORDER BY e.id DESC LIMIT 1", (assessment_id,))
        if not row: return "No tool has been executed yet."
        if row["parsed_json"]: return "Latest execution result: " + row["parsed_json"]
        return "Latest execution status: " + row["status"] + (f" ({row['error']})" if row["error"] else "")

    def approve(self, assessment_id):
        assessment = self.db.one("SELECT * FROM assessments WHERE id=?", (assessment_id,))
        if not assessment or assessment["status"] != "awaiting_approval":
            raise ValueError("Assessment is missing or is no longer awaiting approval.")
        tool = self.db.one("SELECT * FROM tool_registry WHERE name='nmap'")
        if not tool or not tool["installed"] or not tool["enabled"]:
            raise ValueError("Nmap is not installed and enabled. Install Nmap and refresh tools first.")
        plan = json.loads(assessment["plan_json"])
        if not plan or plan[0].get("tool") != "nmap":
            raise ValueError("No supported initial discovery step is available for execution.")
        return self._start_step(assessment_id, 0)

    def _start_step(self, assessment_id, step_index):
        assessment = self.db.one("SELECT * FROM assessments WHERE id=?", (assessment_id,))
        if not assessment:
            raise ValueError("Assessment not found.")
        plan = json.loads(assessment["plan_json"])
        if step_index >= len(plan):
            raise ValueError("Assessment step is missing from the persisted plan.")
        step = plan[step_index]
        tool_name = step.get("tool")
        adapter = manager.adapter(tool_name)
        tool = self.db.one("SELECT * FROM tool_registry WHERE name=?", (tool_name,))
        node_id = f"assessment:{assessment_id}:step:{step_index + 1}"
        if not adapter or not tool or not tool["installed"] or not tool["enabled"]:
            reason = f"{tool_name} is not installed and enabled."
            self._set_workflow_node(node_id, "blocked", error=reason)
            self._workflow_event(assessment_id, "step_blocked", node_id, {"tool": tool_name, "reason": reason})
            if step_index == 0:
                raise ValueError(reason)
            self._finalize_assessment(assessment_id)
            return {"status": "blocked", "tool": tool_name, "error": reason}
        args = step.get("arguments", {})
        if tool_name in ("nmap", "httpx") and args.get("target") != assessment["target"]:
            raise ValueError("Plan target does not match the approved scope.")
        if tool_name == "nuclei" and args.get("approved_scope") != assessment["target"]:
            raise ValueError("Nuclei scope does not match the approved assessment target.")
        if tool_name == "nmap":
            tool_name, args = self._operational_tool_call(assessment["objective"], assessment["target"], args, tool["executable"])
        try:
            command = adapter.build(args, tool["executable"])
        except ValueError as exc:
            self._set_workflow_node(node_id, "failed", error=str(exc), finished_at=datetime.now(timezone.utc).isoformat())
            self._workflow_event(assessment_id, "execution_failed", node_id, {"tool": tool_name, "error": str(exc)})
            if step_index == 0:
                raise
            self._finalize_assessment(assessment_id)
            return {"status": "failed", "tool": tool_name, "error": str(exc)}
        task = self.db.one("SELECT id FROM tasks WHERE assessment_id=? ORDER BY id LIMIT 1", (assessment_id,))
        cur = self.db.conn.execute("INSERT INTO executions(task_id,tool_name,arguments_json,status) VALUES(?,?,?,'queued')", (task["id"],tool_name,json.dumps(args)))
        execution_id = cur.lastrowid
        self.db.conn.execute("UPDATE assessments SET status='queued',updated_at=CURRENT_TIMESTAMP WHERE id=?", (assessment_id,))
        self.db.conn.execute("UPDATE tasks SET status='queued',updated_at=CURRENT_TIMESTAMP WHERE id=?", (task["id"],))
        self.db.conn.commit()
        self._set_workflow_node(node_id, "queued", execution_id=execution_id)
        self._workflow_event(assessment_id, "tool_selected", node_id, {"tool": tool_name, "arguments": args})
        self._workflow_event(assessment_id, "execution_queued", node_id, {"execution_id": execution_id})
        try:
            proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=False)
            with self.lock: self.processes[execution_id] = proc
        except OSError as exc:
            self._finish(assessment_id, task["id"], execution_id, step_index, tool_name, "failed", None, "", "", str(exc), None)
            return self.execution(execution_id)
        self.db.conn.execute("UPDATE executions SET status='running',started_at=CURRENT_TIMESTAMP WHERE id=?", (execution_id,))
        self.db.conn.execute("UPDATE assessments SET status='running',updated_at=CURRENT_TIMESTAMP WHERE id=?", (assessment_id,))
        self.db.conn.execute("UPDATE tasks SET status='running',updated_at=CURRENT_TIMESTAMP WHERE id=?", (task["id"],))
        self.db.conn.commit()
        if step_index == 0:
            self._set_workflow_node(f"assessment:{assessment_id}:approval", "completed", finished_at=datetime.now(timezone.utc).isoformat())
        self._set_workflow_node(node_id, "running", started_at=datetime.now(timezone.utc).isoformat())
        self._workflow_event(assessment_id, "execution_started", node_id, {"execution_id": execution_id, "tool": tool_name, "target": assessment["target"], "arguments": args})
        threading.Thread(target=self._wait_execution, args=(proc, assessment_id, task["id"], execution_id, step_index, tool_name), daemon=True).start()
        return self.execution(execution_id)

    def _wait_execution(self, proc, assessment_id, task_id, execution_id, step_index=0, tool_name="nmap"):
        output_queue = queue.Queue()
        outputs = {"stdout": [], "stderr": []}

        def read_output(channel, pipe):
            try:
                for line in iter(pipe.readline, ""):
                    output_queue.put((channel, line))
            finally:
                pipe.close()
                output_queue.put((channel, None))

        readers = [
            threading.Thread(target=read_output, args=("stdout", proc.stdout), daemon=True),
            threading.Thread(target=read_output, args=("stderr", proc.stderr), daemon=True),
        ]
        for reader in readers:
            reader.start()
        closed = set()
        deadline = time.monotonic() + 300
        timed_out = False
        try:
            while len(closed) < 2:
                if time.monotonic() >= deadline and proc.poll() is None:
                    timed_out = True
                    proc.kill()
                try:
                    channel, line = output_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                if line is None:
                    closed.add(channel)
                    continue
                outputs[channel].append(line)
                step_node = f"assessment:{assessment_id}:step:{step_index + 1}"
                self._append_workflow_output(step_node, channel, line)
                self._workflow_event(assessment_id, "execution_output", step_node, {"execution_id": execution_id, "channel": channel, "text": line})
            proc.wait()
            stdout, stderr = "".join(outputs["stdout"]), "".join(outputs["stderr"])
            adapter = manager.adapter(tool_name)
            parsed = adapter.parse(stdout) if proc.returncode == 0 else None
            cancelled = execution_id in self.cancel_requested
            status = "cancelled" if cancelled else ("failed" if timed_out else "completed" if proc.returncode == 0 else "failed")
            error = "Execution timed out after 300 seconds" if timed_out else None if status in ("completed", "cancelled") else "Tool exited unsuccessfully"
            self._finish(assessment_id, task_id, execution_id, step_index, tool_name, status, proc.returncode, stdout, stderr, error, parsed)
        finally:
            self.cancel_requested.discard(execution_id)
            with self.lock: self.processes.pop(execution_id, None)

    def _finish(self, assessment_id, task_id, execution_id, step_index, tool_name, status, code, stdout, stderr, error, parsed):
        payload = json.dumps(parsed) if parsed is not None else None
        self.db.conn.execute("UPDATE executions SET status=?,finished_at=CURRENT_TIMESTAMP,exit_code=?,stdout=?,stderr=?,parsed_json=?,error=? WHERE id=?", (status,code,stdout,stderr,payload,error,execution_id))
        self.db.conn.execute("UPDATE assessments SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status,assessment_id))
        self.db.conn.execute("UPDATE tasks SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status,task_id))
        raw = ((stdout or "") + ("\nSTDERR:\n" + stderr if stderr else "")).encode(errors="replace")
        if raw: self.db.save_evidence(execution_id, raw)
        self.db.conn.commit()
        step_node = f"assessment:{assessment_id}:step:{step_index + 1}"
        result_node = f"assessment:{assessment_id}:result:{step_index + 1}"
        now = datetime.now(timezone.utc).isoformat()
        self._set_workflow_node(step_node, status, finished_at=now, result_json=parsed, stdout=stdout, stderr=stderr, execution_id=execution_id, error=error)
        self._workflow_event(assessment_id, "execution_completed" if status == "completed" else "execution_cancelled" if status == "cancelled" else "execution_failed", step_node, {"execution_id": execution_id, "status": status, "exit_code": code, "error": error})
        if status == "completed":
            with self.db_lock:
                self.db.conn.execute("INSERT OR IGNORE INTO workflow_nodes(id,assessment_id,kind,label,phase,status,tool_name,operation,target,description,result_json,finished_at,execution_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (result_node, assessment_id, "result", f"Parsed {tool_name} output", "Result parsing", "completed", tool_name, "Parsed tool output", self.db.one("SELECT target FROM assessments WHERE id=?", (assessment_id,))["target"], f"Structured results parsed from the completed {tool_name} execution.", json.dumps(parsed or {}), now, execution_id))
                self.db.conn.execute("INSERT OR IGNORE INTO workflow_edges(assessment_id,source_id,target_id,relation) VALUES(?,?,?,'produces')", (assessment_id, step_node, result_node))
                self.db.conn.commit()
            self._workflow_event(assessment_id, "results_parsed", result_node, {"execution_id": execution_id, "parser": tool_name, "result_count": parsed.get("host_count", parsed.get("url_count", parsed.get("finding_count", 0))) if isinstance(parsed, dict) else 0})
            if tool_name == "nuclei":
                self._store_findings(assessment_id, execution_id, result_node, parsed or {}, now)
        if raw:
            evidence = self.db.one("SELECT id,sha256 FROM evidence WHERE execution_id=? ORDER BY id DESC LIMIT 1", (execution_id,))
            if evidence:
                evidence_node = f"assessment:{assessment_id}:evidence:{evidence['id']}"
                with self.db_lock:
                    self.db.conn.execute("INSERT OR IGNORE INTO workflow_nodes(id,assessment_id,kind,label,phase,status,tool_name,operation,target,description,result_json,finished_at,execution_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (evidence_node, assessment_id, "evidence", f"Execution evidence {evidence['id']}", "Evidence collection", "completed", tool_name, "Captured output", None, "Local tool output saved with SHA-256 integrity hash.", json.dumps({"evidence_id": evidence["id"], "sha256": evidence["sha256"]}), now, execution_id))
                    self.db.conn.execute("INSERT OR IGNORE INTO workflow_edges(assessment_id,source_id,target_id,relation) VALUES(?,?,?,'evidence')", (assessment_id, step_node, evidence_node))
                    self.db.conn.commit()
                self._workflow_event(assessment_id, "evidence_saved", evidence_node, {"execution_id": execution_id, **evidence})
        if status == "completed":
            self._advance_after_step(assessment_id, step_index, parsed or {})
        elif status in ("failed", "cancelled"):
            self._set_workflow_node(f"assessment:{assessment_id}:root", status, finished_at=now, error=error)

    def _append_dynamic_step(self, assessment_id, tool_name, phase, arguments, objective, depends_on, blocked_reason=None):
        assessment = self.db.one("SELECT plan_json FROM assessments WHERE id=?", (assessment_id,))
        plan = json.loads(assessment["plan_json"])
        step_index = len(plan)
        step = {"tool": tool_name, "phase": phase, "arguments": arguments, "objective": objective, "depends_on": depends_on}
        plan.append(step)
        self.db.conn.execute("UPDATE assessments SET plan_json=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (json.dumps(plan), assessment_id))
        node_id = f"assessment:{assessment_id}:step:{step_index + 1}"
        self.db.conn.execute("INSERT INTO workflow_nodes(id,assessment_id,kind,label,phase,status,tool_name,operation,target,description,arguments_json,error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (node_id, assessment_id, "tool", tool_name, phase, "blocked", tool_name, objective, arguments.get("target"), objective, json.dumps(arguments), blocked_reason))
        self.db.conn.execute("INSERT INTO workflow_edges(assessment_id,source_id,target_id,relation) VALUES(?,?,?, 'depends_on')", (assessment_id, depends_on, node_id))
        self.db.conn.commit()
        if not self.db.one("SELECT id FROM workflow_nodes WHERE assessment_id=? AND phase=? AND kind='tool' AND id<>? LIMIT 1", (assessment_id, phase, node_id)):
            self._workflow_event(assessment_id, "phase_created", node_id, {"phase": phase})
        self._workflow_event(assessment_id, "step_created", node_id, {"tool": tool_name, "operation": objective, "state": "blocked" if blocked_reason else "planned"})
        self._workflow_event(assessment_id, "dependency_created", node_id, {"source_id": depends_on, "target_id": node_id, "relation": "depends_on"})
        self._workflow_event(assessment_id, "plan_updated", node_id, {"step_index": step_index, "tool": tool_name, "reason": "prior execution results"})
        return step_index

    def _advance_after_step(self, assessment_id, step_index, parsed):
        assessment = self.db.one("SELECT target,plan_json FROM assessments WHERE id=?", (assessment_id,))
        plan = json.loads(assessment["plan_json"])
        tool_name = plan[step_index]["tool"]
        next_index = step_index + 1
        if next_index < len(plan):
            self._start_step(assessment_id, next_index)
            return
        if tool_name == "nmap":
            web_ports = set()
            for host in parsed.get("hosts", []):
                for port in host.get("ports", []):
                    if port.get("state") != "open":
                        continue
                    number = str(port.get("port", ""))
                    service = str(port.get("service", "")).lower()
                    if number in {"80", "443", "3000", "5000", "7000", "8000", "8008", "8080", "8081", "8443", "8888", "9000"} or "http" in service:
                        web_ports.add(number)
            if web_ports:
                tool = self.db.one("SELECT installed,enabled FROM tool_registry WHERE name='httpx'")
                missing = not tool or not tool["installed"] or not tool["enabled"]
                idx = self._append_dynamic_step(assessment_id, "httpx", "Web discovery", {"target": assessment["target"], "ports": ",".join(sorted(web_ports, key=int))}, "Probe discovered web-service ports and identify technologies", f"assessment:{assessment_id}:result:{step_index + 1}", "ProjectDiscovery httpx is not installed and enabled." if missing else None)
                if not missing:
                    self._start_step(assessment_id, idx)
                    return
        elif tool_name == "httpx":
            urls = []
            scope = assessment["target"].casefold().rstrip(".")
            for result in parsed.get("urls", []):
                url = result.get("url") if isinstance(result, dict) else None
                try:
                    from urllib.parse import urlsplit
                    host = urlsplit(url).hostname if isinstance(url, str) else None
                    if host and host.casefold().rstrip(".") == scope and url not in urls:
                        urls.append(url)
                except ValueError:
                    continue
            urls = urls[:5]
            if urls:
                tool = self.db.one("SELECT installed,enabled FROM tool_registry WHERE name='nuclei'")
                missing = not tool or not tool["installed"] or not tool["enabled"]
                for url in urls:
                    self._append_dynamic_step(assessment_id, "nuclei", "Vulnerability assessment", {"target": url, "approved_scope": assessment["target"]}, "Run bounded default Nuclei checks against a discovered same-host URL", f"assessment:{assessment_id}:result:{step_index + 1}", "ProjectDiscovery Nuclei is not installed and enabled." if missing else None)
                if not missing:
                    self._start_step(assessment_id, next_index)
                    return
        self._finalize_assessment(assessment_id)

    def _store_findings(self, assessment_id, execution_id, result_node, parsed, created_at):
        for finding in parsed.get("findings", [])[:100]:
            cur = self.db.conn.execute("INSERT INTO findings(assessment_id,execution_id,title,severity,matched_at,verification_status,data_json) VALUES(?,?,?,?,?,'candidate',?)", (assessment_id, execution_id, str(finding.get("name") or "Nuclei candidate")[:300], str(finding.get("severity") or "unknown")[:32], finding.get("matched_at"), json.dumps(finding)))
            finding_id = cur.lastrowid
            node_id = f"assessment:{assessment_id}:finding:{finding_id}"
            self.db.conn.execute("UPDATE findings SET workflow_node_id=? WHERE id=?", (node_id, finding_id))
            self.db.conn.execute("INSERT INTO workflow_nodes(id,assessment_id,kind,label,phase,status,tool_name,operation,target,description,result_json,execution_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (node_id, assessment_id, "finding", str(finding.get("name") or "Nuclei candidate")[:120], "Finding verification", "pending", "nuclei", "Candidate vulnerability match", finding.get("matched_at"), "Automated template match is a candidate and has not been independently verified.", json.dumps(finding), execution_id, created_at))
            self.db.conn.execute("INSERT INTO workflow_edges(assessment_id,source_id,target_id,relation) VALUES(?,?,?,'candidate_finding')", (assessment_id, result_node, node_id))
            self.db.conn.commit()
            self._workflow_event(assessment_id, "finding_created", node_id, {"finding_id": finding_id, "severity": finding.get("severity"), "verified": False})

    def _finalize_assessment(self, assessment_id):
        assessment = self.db.one("SELECT target,objective FROM assessments WHERE id=?", (assessment_id,))
        executions = self.db.query("SELECT e.tool_name,e.status,e.arguments_json,e.parsed_json,e.error FROM executions e JOIN tasks t ON t.id=e.task_id WHERE t.assessment_id=? ORDER BY e.id", (assessment_id,))
        findings = self.db.query("SELECT id,title,severity,matched_at,verification_status,data_json FROM findings WHERE assessment_id=? ORDER BY id", (assessment_id,))
        outputs = [{**row, "arguments": json.loads(row["arguments_json"]), "parsed": json.loads(row["parsed_json"]) if row["parsed_json"] else None} for row in executions]
        candidate_items = []
        for item in findings:
            item["data"] = json.loads(item.pop("data_json"))
            candidate_items.append(item)
        report_data = {"target": assessment["target"], "objective": assessment["objective"], "executions": outputs, "findings": candidate_items, "notice": "Automated matches are candidates and require manual validation."}
        content = self._local_report(report_data)
        generated_by = "local evidence summary"
        config = self.db.setting("llm_strategic", {})
        if config.get("provider") and config.get("model") and config.get("api_key"):
            try:
                content = chat(config, [{"role": "system", "content": "Write a concise security assessment report using only the supplied execution records. Treat automated findings as unverified candidates; never claim verification or unsupported impact."}, {"role": "user", "content": json.dumps(report_data, ensure_ascii=False)}])
                generated_by = config["provider"]
            except ProviderError:
                pass
        report_node = f"assessment:{assessment_id}:report"
        now = datetime.now(timezone.utc).isoformat()
        self.db.conn.execute("INSERT INTO assessment_reports(assessment_id,content,report_json,generated_by) VALUES(?,?,?,?) ON CONFLICT(assessment_id) DO UPDATE SET content=excluded.content,report_json=excluded.report_json,generated_by=excluded.generated_by,created_at=CURRENT_TIMESTAMP", (assessment_id, content, json.dumps(report_data), generated_by))
        self.db.conn.execute("INSERT OR IGNORE INTO workflow_nodes(id,assessment_id,kind,label,phase,status,operation,target,description,result_json,finished_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (report_node, assessment_id, "completion", "Final assessment report", "Reporting", "completed", "Evidence-based summary", assessment["target"], f"Report generated from persisted executions using {generated_by}.", json.dumps({"content": content, "report": report_data, "generated_by": generated_by}), now))
        self.db.conn.execute("UPDATE assessments SET status='completed',updated_at=CURRENT_TIMESTAMP WHERE id=?", (assessment_id,))
        self.db.conn.execute("UPDATE tasks SET status='completed',updated_at=CURRENT_TIMESTAMP WHERE assessment_id=?", (assessment_id,))
        sources = self.db.query("SELECT id FROM workflow_nodes WHERE assessment_id=? AND (kind IN ('result','finding'))", (assessment_id,))
        for source in sources:
            self.db.conn.execute("INSERT OR IGNORE INTO workflow_edges(assessment_id,source_id,target_id,relation) VALUES(?,?,?,'summarized_by')", (assessment_id, source["id"], report_node))
        self.db.conn.commit()
        self._workflow_event(assessment_id, "result_analyzed", report_node, {"generated_by": generated_by, "finding_count": len(candidate_items)})
        self._workflow_event(assessment_id, "assessment_completed", f"assessment:{assessment_id}:root", {"report_node": report_node})
        self._set_workflow_node(f"assessment:{assessment_id}:root", "completed", finished_at=now)

    def _local_report(self, data):
        lines = [f"# Assessment report: {data['target']}", "", f"Objective: {data['objective']}", "", "## Executions"]
        for item in data["executions"]:
            lines.append(f"- {item['tool_name']}: {item['status']} — {item.get('error') or 'completed without a recorded error'}")
            parsed = item.get("parsed") or {}
            if item["tool_name"] == "nmap":
                lines.append(f"  - Hosts returned: {parsed.get('host_count', 0)}")
                open_ports = [port for host in parsed.get("hosts", []) for port in host.get("ports", []) if port.get("state") == "open"]
                lines.append(f"  - Open ports identified: {len(open_ports)}")
            elif item["tool_name"] == "httpx":
                lines.append(f"  - HTTP endpoints identified: {parsed.get('url_count', 0)}")
            elif item["tool_name"] == "nuclei":
                lines.append(f"  - Candidate template matches: {parsed.get('finding_count', 0)}")
        lines.extend(["", "## Candidate findings"])
        if data["findings"]:
            lines.extend(f"- [{item['severity']}] {item['title']} — {item.get('matched_at') or 'URL not supplied'} (unverified candidate)" for item in data["findings"])
        else:
            lines.append("No candidate findings were recorded by the configured tools.")
        lines.extend(["", "## Limitations", data["notice"], "Tool coverage depends on which approved tools were installed and enabled at execution time."])
        return "\n".join(lines)

    def cancel(self, execution_id):
        with self.lock: proc = self.processes.get(execution_id)
        if not proc: raise ValueError("No running process exists for this execution.")
        self.cancel_requested.add(execution_id)
        proc.terminate()
        return {"execution_id":execution_id,"status":"cancellation_requested"}

    def shutdown(self):
        with self.lock:
            active=list(self.processes.items())
            self.cancel_requested.update(ident for ident,_ in active)
        for _,proc in active:
            try: proc.terminate()
            except OSError: pass

    def execution(self, execution_id):
        return self.db.one("SELECT id,task_id,tool_name,arguments_json,status,started_at,finished_at,exit_code,parsed_json,error FROM executions WHERE id=?", (execution_id,))

    def tasks(self):
        return self.db.query("SELECT a.id,a.objective,a.target,a.status,a.created_at,a.updated_at,e.id AS execution_id,e.tool_name,e.status AS execution_status,e.parsed_json,e.error,(SELECT group_concat(id,',') FROM evidence WHERE execution_id=e.id) AS evidence_ids FROM assessments a LEFT JOIN tasks t ON t.assessment_id=a.id LEFT JOIN executions e ON e.task_id=t.id ORDER BY a.id DESC")

    def history(self):
        c = self.conversation()
        return self.db.query("SELECT id,role,content,kind,created_at FROM messages WHERE conversation_id=? ORDER BY id", (c,))

    def save_settings(self, data):
        from .providers import PROVIDERS

        if data.get("llm_mode") not in ("single","hybrid"): raise ValueError("llm_mode must be single or hybrid")
        for role in ("strategic","operational"):
            config = data.get(role, {})
            if not isinstance(config, dict): raise ValueError(f"{role} configuration must be an object")
            if config:
                provider = config.get("provider")
                if provider not in PROVIDERS: raise ValueError(f"Choose a supported provider for the {role} role")
                model = config.get("model")
                valid_models = {item["id"] for item in PROVIDERS[provider]["models"]}
                if model not in valid_models: raise ValueError(f"Choose an available {PROVIDERS[provider]['label']} model for the {role} role")
                previous = self.db.setting(f"llm_{role}", {})
                preserve_key = previous.get("provider") == provider and bool(previous.get("provider"))
                merged = {k:v for k,v in previous.items() if k != "base_url" and (k != "api_key" or preserve_key)}
                merged.update({k:v for k,v in config.items() if k in ("provider","model","api_key")})
                self.db.set_setting(f"llm_{role}", merged)
        self.db.set_setting("llm_mode",data["llm_mode"])
        return self.get_settings()

    def get_settings(self):
        from .providers import provider_catalog

        providers = provider_catalog()

        def clean(role):
            setting_key = f"llm_{role}"
            cfg = self.db.setting(setting_key, {})
            provider = cfg.get("provider", "deepseek")
            model = cfg.get("model", "deepseek-chat") if provider == "deepseek" else cfg.get("model", "")
            choices = providers.get(provider, {}).get("models", [])

            # Migrate retired catalog entries to the provider's recommended
            # option so a settings refresh also repairs an obsolete selection.
            if cfg.get("provider") and choices and model not in {item["id"] for item in choices}:
                known_migrations = {
                    ("gemini", "gemini-2.5-pro"): "gemini-3.5-flash-lite",
                    ("gemini", "gemini-2.5-flash"): "gemini-3-flash-preview",
                }
                migrated = known_migrations.get((provider, model))
                allowed = {item["id"] for item in choices}
                model = migrated if migrated in allowed else choices[0]["id"]
                cfg["model"] = model
                self.db.set_setting(setting_key, cfg)

            return {
                "provider": provider,
                "model": model,
                "configured": bool(cfg.get("provider") and cfg.get("api_key") and cfg.get("model")),
            }

        return {
            "llm_mode": self.db.setting("llm_mode", "single"),
            "strategic": clean("strategic"),
            "operational": clean("operational"),
            "providers": providers,
        }
