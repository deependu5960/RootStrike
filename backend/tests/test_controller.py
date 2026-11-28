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
        self.assertEqual(settings["strategic"]["model"], "gemini-3.1-pro-preview")
        self.assertEqual(self.db.setting("llm_strategic")["model"], "gemini-3.1-pro-preview")
        self.assertTrue(settings["strategic"]["configured"])

if __name__=="__main__": unittest.main()
