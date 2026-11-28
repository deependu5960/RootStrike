from __future__ import annotations
import json
import os
import subprocess
import threading
from datetime import datetime, timezone
from .providers import chat, ProviderError
from .routing import route
from .tools import manager

SYSTEM = "You are ROOTSTRIKE, a careful cybersecurity assistant. Distinguish education from action. Never claim tools were run unless execution records prove it. Only discuss authorized security work. Explain uncertainty and evidence."

class Controller:
    def __init__(self, db):
        self.db = db
        self.processes: dict[int, subprocess.Popen] = {}
        self.cancel_requested: set[int] = set()
        self.lock = threading.Lock()
        manager.refresh(db)
        self.get_settings()  # migrate provider model IDs from prior versions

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
                plan, plan_source = self._assessment_plan(text, target)
                # URL path/scheme are intentionally excluded from current single-host scope.
                cur = self.db.conn.execute("INSERT INTO assessments(conversation_id,objective,target,status,plan_json) VALUES(?,?,?,?,?)", (conversation,text,target,"awaiting_approval",json.dumps(plan)))
                assessment = cur.lastrowid
                task_cur = self.db.conn.execute("INSERT INTO tasks(assessment_id,objective,status) VALUES(?,?,?)", (assessment,text,"awaiting_approval"))
                task_id = task_cur.lastrowid
                self.db.conn.commit()
                answer = f"Assessment {assessment} is prepared for **{target}**. {plan_source} Proposed steps: " + "; ".join(f"{s['tool']}: {s['objective']}" for s in plan) + " Confirm authorization and review the proposed scope. Use the Approve and run button to execute the first step."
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

    def _llm_reply(self, text, conversation, role):
        mode = self.db.setting("llm_mode", "single")
        key = "operational" if mode == "hybrid" else "strategic"
        config = {"provider": "deepseek", "model": "deepseek-chat", **self.db.setting(f"llm_{key}", {})}
        history = self.db.query("SELECT role,content FROM messages WHERE conversation_id=? AND kind!='error' ORDER BY id DESC LIMIT 12", (conversation,))[::-1]
        messages = [{"role":"system","content":SYSTEM}] + [{"role":x["role"],"content":x["content"]} for x in history]
        return chat(config, messages)

    def _assessment_plan(self, objective, target):
        baseline = [{"tool":"nmap","arguments":{"target":target,"ports":"1-1024"},"objective":"Discover services on the single approved host"}]
        config = self.db.setting("llm_strategic", {})
        if not (config.get("api_key") and config.get("provider") and config.get("model")):
            return baseline, "Fixed local baseline; configure a Strategic model for LLM planning."
        available = [x["name"] for x in manager.refresh(self.db) if x["installed"] and x["enabled"]]
        prompt = ("Create a bounded JSON plan. Available tools: " + json.dumps(available)
                  + ". Return only {\"steps\":[{\"tool\":\"nmap\",\"arguments\":{\"target\":\"...\",\"ports\":\"...\"},\"objective\":\"...\"}]}. "
                  + "Use only available tools, at most 3 steps, and exactly the supplied target. No exploit, script, or shell arguments. Target: "
                  + target + " Objective: " + objective)
        try:
            raw = chat(config, [{"role":"system","content":"Plan authorized, scoped security assessments. Output only valid JSON."},{"role":"user","content":prompt}])
            steps = json.loads(raw).get("steps")
            if not isinstance(steps,list) or not 1 <= len(steps) <= 3: raise ValueError("invalid step count")
            validated=[]
            for step in steps:
                if not isinstance(step,dict) or step.get("tool") != "nmap" or "nmap" not in available: raise ValueError("tool is not registered and enabled")
                args=step.get("arguments",{})
                if not isinstance(args,dict) or args.get("target") != target: raise ValueError("target escaped scope")
                if set(args)-{"target","ports"}: raise ValueError("unexpected tool arguments")
                manager.adapter("nmap").build({"target":target,"ports":args.get("ports","1-1024")},"nmap")
                validated.append({"tool":"nmap","arguments":{"target":target,"ports":args.get("ports","1-1024")},"objective":str(step.get("objective","Service discovery"))[:300]})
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
        task = self.db.one("SELECT id FROM tasks WHERE assessment_id=? ORDER BY id LIMIT 1", (assessment_id,))
        plan = json.loads(assessment["plan_json"])
        if not plan or plan[0].get("tool") != "nmap": raise ValueError("No supported plan step is available for execution.")
        args = plan[0].get("arguments", {})
        if args.get("target") != assessment["target"]: raise ValueError("Plan target does not match the approved scope.")
        adapter = manager.adapter("nmap")
        tool_name, args = self._operational_tool_call(assessment["objective"], assessment["target"], args, tool["executable"])
        if tool_name != "nmap": raise ValueError("Unregistered tool selection was rejected.")
        command = adapter.build(args, tool["executable"])
        cur = self.db.conn.execute("INSERT INTO executions(task_id,tool_name,arguments_json,status,started_at) VALUES(?,?,?,'running',CURRENT_TIMESTAMP)", (task["id"],"nmap",json.dumps(args)))
        execution_id = cur.lastrowid
        self.db.conn.execute("UPDATE assessments SET status='running',updated_at=CURRENT_TIMESTAMP WHERE id=?", (assessment_id,))
        self.db.conn.execute("UPDATE tasks SET status='running',updated_at=CURRENT_TIMESTAMP WHERE id=?", (task["id"],))
        self.db.conn.commit()
        try:
            proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=False)
            with self.lock: self.processes[execution_id] = proc
        except OSError as exc:
            self._finish(assessment_id, task["id"], execution_id, "failed", None, "", "", str(exc), None)
            return self.execution(execution_id)
        threading.Thread(target=self._wait_execution, args=(proc, assessment_id, task["id"], execution_id), daemon=True).start()
        return self.execution(execution_id)

    def _wait_execution(self, proc, assessment_id, task_id, execution_id):
        try:
            stdout, stderr = proc.communicate(timeout=300)
            if proc.returncode is None: raise subprocess.TimeoutExpired(proc.args, 300)
            adapter = manager.adapter("nmap")
            parsed = adapter.parse(stdout) if proc.returncode == 0 else None
            cancelled = execution_id in self.cancel_requested
            status = "cancelled" if cancelled else ("completed" if proc.returncode == 0 else "failed")
            self._finish(assessment_id, task_id, execution_id, status, proc.returncode, stdout, stderr, None if status in ("completed","cancelled") else "Tool exited unsuccessfully", parsed)
        except subprocess.TimeoutExpired:
            proc.kill(); stdout, stderr = proc.communicate()
            self._finish(assessment_id, task_id, execution_id, "failed", proc.returncode, stdout, stderr, "Execution timed out after 300 seconds", None)
        finally:
            self.cancel_requested.discard(execution_id)
            with self.lock: self.processes.pop(execution_id, None)

    def _finish(self, assessment_id, task_id, execution_id, status, code, stdout, stderr, error, parsed):
        payload = json.dumps(parsed) if parsed is not None else None
        self.db.conn.execute("UPDATE executions SET status=?,finished_at=CURRENT_TIMESTAMP,exit_code=?,stdout=?,stderr=?,parsed_json=?,error=? WHERE id=?", (status,code,stdout,stderr,payload,error,execution_id))
        self.db.conn.execute("UPDATE assessments SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status,assessment_id))
        self.db.conn.execute("UPDATE tasks SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status,task_id))
        raw = ((stdout or "") + ("\nSTDERR:\n" + stderr if stderr else "")).encode(errors="replace")
        if raw: self.db.save_evidence(execution_id, raw)
        self.db.conn.commit()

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
                    ("gemini", "gemini-2.5-pro"): "gemini-3.1-pro-preview",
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
