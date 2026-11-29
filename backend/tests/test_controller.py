import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rootstrike.controller import Controller
from rootstrike.db import Database

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Database(Path(self.tmp.name)/"rootstrike.sqlite3")
        self.controller=Controller(self.db)
    def tearDown(self):
        self.db.conn.close(); self.tmp.cleanup()
    def test_security_question_stays_chat(self):
        result = self.controller.respond("What is Nmap?")
        self.assertTrue(result["error"])
        self.assertIn("API key", result["answer"])
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"],0)
        self.assertEqual(self.db.one("SELECT kind FROM messages WHERE role='user'")["kind"],"chat")
        self.assertEqual(self.db.one("SELECT kind FROM messages WHERE role='assistant'")["kind"],"error")
    def test_targeted_request_waits_for_approval(self):
        result=self.controller.respond("Scan authorized target example.com")
        assessment=self.db.one("SELECT * FROM assessments WHERE id=?",(result["assessment_id"],))
        self.assertTrue(result["requires_approval"])
        self.assertEqual(assessment["target"],"example.com")
        self.assertEqual(assessment["status"],"awaiting_approval")
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM executions")["n"],0)
        plan=json.loads(assessment["plan_json"])
        self.assertEqual(plan[0]["tool"],"nmap")

    def test_workflow_snapshot_is_backend_generated_and_approval_gated(self):
        result = self.controller.respond("Scan authorized target example.com")
        workflow = self.controller.workflow_snapshot(result["assessment_id"])
        statuses = {node["kind"]: node["status"] for node in workflow["nodes"]}
        self.assertEqual(statuses["assessment"], "awaiting_approval")
        self.assertEqual(statuses["approval"], "waiting_approval")
        self.assertEqual(statuses["tool"], "blocked")
        self.assertTrue(any(edge["source_id"].endswith(":approval") for edge in workflow["edges"]))
        self.assertEqual(workflow["events"][-1]["event_type"], "step_created")

    def test_completed_execution_updates_workflow_and_creates_result_node(self):
        result = self.controller.respond("Scan authorized target example.com")
        assessment_id = result["assessment_id"]
        task_id = self.db.one("SELECT id FROM tasks WHERE assessment_id=?", (assessment_id,))["id"]
        execution_id = self.db.conn.execute("INSERT INTO executions(task_id,tool_name,arguments_json,status) VALUES(?,?,?,'running')", (task_id, "nmap", json.dumps({"target":"example.com","ports":"1-1024"}))).lastrowid
        self.db.conn.commit()
        xml = '<nmaprun><host><address addr="192.0.2.4" addrtype="ipv4"/><ports><port protocol="tcp" portid="22"><state state="open"/><service name="ssh"/></port></ports></host></nmaprun>'
        with patch.object(self.db, "save_evidence", return_value={"sha256":"test"}):
            self.controller._finish(assessment_id, task_id, execution_id, 0, "nmap", "completed", 0, xml, "", None, {"hosts":[{"addresses":["192.0.2.4"],"ports":[{"port":"22","protocol":"tcp","state":"open","service":"ssh"}]}],"host_count":1})
        workflow = self.controller.workflow_snapshot(assessment_id)
        states = {node["kind"]: node["status"] for node in workflow["nodes"]}
        tool_node = next(node for node in workflow["nodes"] if node["kind"] == "tool" and node["tool_name"] == "nmap")
        self.assertEqual(states["assessment"], "completed")
        self.assertEqual(tool_node["status"], "completed")
        self.assertTrue(any(node["kind"] == "result" and node["tool_name"] == "nmap" for node in workflow["nodes"]))
        self.assertIn("results_parsed", [event["event_type"] for event in workflow["events"]])
        report = self.db.one("SELECT content,generated_by FROM assessment_reports WHERE assessment_id=?", (assessment_id,))
        self.assertEqual(report["generated_by"], "local evidence summary")
        self.assertIn("Open ports identified: 1", report["content"])

    def test_backend_restart_marks_orphaned_execution_interrupted(self):
        result = self.controller.respond("Scan authorized target example.com")
        assessment_id = result["assessment_id"]
        task_id = self.db.one("SELECT id FROM tasks WHERE assessment_id=?", (assessment_id,))["id"]
        self.db.conn.execute("INSERT INTO executions(task_id,tool_name,arguments_json,status) VALUES(?,?,?,'running')", (task_id, "nmap", json.dumps({"target":"example.com","ports":"1-1024"})))
        self.db.conn.execute("UPDATE assessments SET status='running' WHERE id=?", (assessment_id,))
        self.db.conn.execute("UPDATE tasks SET status='running' WHERE id=?", (task_id,))
        self.db.conn.commit()
        restarted = Controller(self.db)
        workflow = restarted.workflow_snapshot(assessment_id)
        self.assertEqual(workflow["assessment"]["status"], "interrupted")
        self.assertIn("execution_interrupted", [event["event_type"] for event in workflow["events"]])

    def test_nmap_results_create_httpx_step_only_for_open_web_ports(self):
        result = self.controller.respond("Scan authorized target example.com")
        assessment_id = result["assessment_id"]
        self.db.conn.execute("INSERT INTO workflow_nodes(id,assessment_id,kind,label,phase,status) VALUES(?,?,?,?,?,'completed')", (f"assessment:{assessment_id}:result:1", assessment_id, "result", "Nmap result", "Result parsing"))
        self.db.conn.execute("UPDATE tool_registry SET installed=1,enabled=1,executable='httpx-test' WHERE name='httpx'")
        self.db.conn.commit()
        parsed = {"hosts": [{"ports": [{"port": "443", "state": "open", "service": "https"}, {"port": "22", "state": "open", "service": "ssh"}]}]}
        with patch.object(self.controller, "_start_step", return_value={"status": "queued"}) as start:
            self.controller._advance_after_step(assessment_id, 0, parsed)
        start.assert_called_once_with(assessment_id, 1)
        assessment = self.db.one("SELECT plan_json FROM assessments WHERE id=?", (assessment_id,))
        plan = json.loads(assessment["plan_json"])
        self.assertEqual([step["tool"] for step in plan], ["nmap", "httpx"])
        self.assertEqual(plan[1]["arguments"]["ports"], "443")
        node = self.db.one("SELECT status,phase FROM workflow_nodes WHERE id=?", (f"assessment:{assessment_id}:step:2",))
        self.assertEqual(node["status"], "blocked")  # queued by the mocked starter, not fabricated as running
        self.assertEqual(node["phase"], "Web discovery")

    def test_httpx_results_add_only_same_host_nuclei_branches(self):
        result = self.controller.respond("Scan authorized target example.com")
        assessment_id = result["assessment_id"]
        self.db.conn.execute("INSERT INTO workflow_nodes(id,assessment_id,kind,label,phase,status) VALUES(?,?,?,?,?,'completed')", (f"assessment:{assessment_id}:result:1", assessment_id, "result", "Nmap result", "Result parsing"))
        self.db.conn.execute("INSERT INTO workflow_nodes(id,assessment_id,kind,label,phase,status) VALUES(?,?,?,?,?,'completed')", (f"assessment:{assessment_id}:result:2", assessment_id, "result", "httpx result", "Result parsing"))
        self.db.conn.execute("UPDATE tool_registry SET installed=1,enabled=1,executable='nuclei-test' WHERE name='nuclei'")
        self.db.conn.commit()
        httpx_index = self.controller._append_dynamic_step(assessment_id, "httpx", "Web discovery", {"target": "example.com", "ports": "443"}, "Probe web services", f"assessment:{assessment_id}:result:1")
        urls = {"urls": [{"url": "https://example.com/"}, {"url": "https://other.example/"}]}
        with patch.object(self.controller, "_start_step", return_value={"status": "queued"}) as start:
            self.controller._advance_after_step(assessment_id, httpx_index, urls)
        start.assert_called_once_with(assessment_id, httpx_index + 1)
        plan = json.loads(self.db.one("SELECT plan_json FROM assessments WHERE id=?", (assessment_id,))["plan_json"])
        self.assertEqual([step["tool"] for step in plan], ["nmap", "httpx", "nuclei"])
        self.assertEqual(plan[-1]["arguments"]["target"], "https://example.com/")
        edge = self.db.one("SELECT source_id FROM workflow_edges WHERE target_id=?", (f"assessment:{assessment_id}:step:3",))
        self.assertEqual(edge["source_id"], f"assessment:{assessment_id}:result:2")

    def test_invalid_target_is_rejected_before_workflow_creation(self):
        result = self.controller.respond("Scan authorized target 999.999.999.999")
        self.assertTrue(result["error"])
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"], 0)

    def test_normal_chat_emits_real_provider_chunks_and_persists_answer(self):
        with patch("rootstrike.controller.stream_chat", return_value=iter(["Hello", " world"])):
            events = list(self.controller.stream_response("Hello"))
        self.assertEqual([item["event"] for item in events], ["message_start", "content_delta", "content_delta", "message_complete"])
        saved = self.db.one("SELECT content FROM messages WHERE role='assistant'")
        self.assertEqual(saved["content"], "Hello world")

    def test_interrupted_chat_persists_partial_provider_output(self):
        with patch("rootstrike.controller.stream_chat", return_value=iter(["partial answer", " never received"])):
            stream = self.controller.stream_response("Hello")
            next(stream)  # message_start
            next(stream)  # first provider delta
            stream.close()
        saved = self.db.one("SELECT content,kind FROM messages WHERE role='assistant'")
        self.assertEqual(saved["content"], "partial answer")
        self.assertEqual(saved["kind"], "interrupted")

    def test_chat_cancel_returns_protocol_event_without_starting_provider(self):
        with patch("rootstrike.controller.stream_chat") as stream:
            response = self.controller.stream_response("Hello", "stream-test")
            self.assertEqual(next(response)["event"], "message_start")
            self.controller.cancel_chat_stream("stream-test")
            self.assertEqual(next(response)["event"], "stream_cancelled")
            stream.assert_not_called()

    def test_assessment_chat_stream_delivers_approval_payload(self):
        events = list(self.controller.stream_response("Scan authorized target example.com"))
        self.assertEqual(events[-1]["event"], "message_complete")
        self.assertTrue(events[-1]["data"]["requires_approval"])
    def test_followup_does_not_duplicate_assessment(self):
        self.controller.respond("Scan authorized target example.com")
        result=self.controller.respond("What did the previous scan find?")
        self.assertEqual(result["intent"],"task_followup")
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"],1)
    def test_missing_target_does_not_create_assessment(self):
        self.controller.respond("Scan this authorized target")
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"],0)
    def test_settings_keep_secret_when_password_field_blank(self):
        self.db.set_setting("llm_strategic",{"api_key":"secret","provider":"deepseek","model":"deepseek-chat"})
        self.controller.save_settings({"llm_mode":"single","strategic":{"provider":"deepseek","model":"deepseek-reasoner"},"operational":{}})
        self.assertEqual(self.db.setting("llm_strategic")["api_key"],"secret")

    def test_settings_reject_unknown_provider_model(self):
        with self.assertRaisesRegex(ValueError, "available"):
            self.controller.save_settings({"llm_mode":"single","strategic":{"provider":"deepseek","model":"user-entered-model"},"operational":{}})

    def test_legacy_openai_compatible_key_is_not_reused_for_provider(self):
        self.db.set_setting("llm_strategic",{"api_key":"legacy-key","model":"legacy-model"})
        result = self.controller.save_settings({"llm_mode":"single","strategic":{"provider":"gemini","model":"gemini-3.1-pro-preview"},"operational":{}})
        self.assertFalse(result["strategic"]["configured"])
        self.assertNotIn("api_key", self.db.setting("llm_strategic"))

    def test_retired_gemini_model_is_migrated_to_recommended_model(self):
        self.db.set_setting("llm_strategic", {"provider":"gemini", "model":"gemini-2.5-pro", "api_key":"saved"})
        settings = self.controller.get_settings()
        self.assertEqual(settings["strategic"]["model"], "gemini-3.5-flash-lite")
        self.assertEqual(self.db.setting("llm_strategic")["model"], "gemini-3.5-flash-lite")
        self.assertTrue(settings["strategic"]["configured"])

if __name__=="__main__": unittest.main()
