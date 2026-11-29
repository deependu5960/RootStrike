import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from rootstrike.api import create_app
from rootstrike.db import Database


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.tmp.name) / "api.sqlite3")
        self.client = TestClient(create_app(db=self.database))
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_health_and_provider_catalog(self):
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")
        settings = self.client.get("/api/settings").json()
        self.assertEqual(set(settings["providers"]), {"deepseek", "gemini", "claude", "openai"})

    def test_chat_explains_missing_provider_key_and_saves_exchange(self):
        result = self.client.post("/api/chat", json={"message": "Explain XSS"}).json()
        self.assertTrue(result["error"])
        self.assertIn("API key", result["answer"])
        history = self.client.get("/api/history").json()
        self.assertEqual([message["role"] for message in history[-2:]], ["user", "assistant"])

    def test_assessment_workflow_snapshot_and_global_monitor_routes(self):
        proposal = self.client.post("/api/chat", json={"message": "Scan authorized target example.com"}).json()
        self.assertTrue(proposal["requires_approval"])
        graph = self.client.get(f"/api/assessments/{proposal['assessment_id']}/workflow").json()
        self.assertEqual(graph["assessment"]["status"], "awaiting_approval")
        self.assertTrue(any(node["kind"] == "tool" and node["status"] == "blocked" for node in graph["nodes"]))
        overview = self.client.get("/api/workflow/overview").json()
        self.assertEqual(overview["waiting_approval_count"], 1)

    def test_chat_stream_endpoint_returns_provider_native_sse_events(self):
        response = self.client.post("/api/chat/stream", json={"message": "Hello"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        self.assertIn("event: message_start", response.text)
        self.assertIn("event: provider_error", response.text)


if __name__ == "__main__":
    unittest.main()
