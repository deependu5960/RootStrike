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


if __name__ == "__main__":
    unittest.main()
