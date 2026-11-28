import json
import tempfile
import unittest
from pathlib import Path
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
        result=self.controller.respond("What is Nmap?")
        self.assertEqual(result["intent"],"cybersecurity_question")
        self.assertIsNone(result.get("assessment_id"))
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"],0)
        self.assertEqual(self.db.one("SELECT kind FROM messages WHERE role='user'")["kind"],"chat")
    def test_targeted_request_waits_for_approval(self):
        result=self.controller.respond("Scan authorized target example.com")
        assessment=self.db.one("SELECT * FROM assessments WHERE id=?",(result["assessment_id"],))
        self.assertTrue(result["requires_approval"])
        self.assertEqual(assessment["target"],"example.com")
        self.assertEqual(assessment["status"],"awaiting_approval")
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM executions")["n"],0)
        plan=json.loads(assessment["plan_json"])
        self.assertEqual(plan[0]["tool"],"nmap")
    def test_followup_does_not_duplicate_assessment(self):
        self.controller.respond("Scan authorized target example.com")
        result=self.controller.respond("What did the previous scan find?")
        self.assertEqual(result["intent"],"task_followup")
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"],1)
    def test_missing_target_does_not_create_assessment(self):
        self.controller.respond("Scan this authorized target")
        self.assertEqual(self.db.one("SELECT count(*) AS n FROM assessments")["n"],0)
    def test_settings_keep_secret_when_password_field_blank(self):
        self.db.set_setting("llm_strategic",{"api_key":"secret","model":"m"})
        self.controller.save_settings({"llm_mode":"single","strategic":{"model":"m2"},"operational":{}})
        self.assertEqual(self.db.setting("llm_strategic")["api_key"],"secret")

if __name__=="__main__": unittest.main()
