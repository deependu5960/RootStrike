import unittest
from unittest.mock import patch

from rootstrike.providers import ProviderError, chat, provider_catalog, stream_chat


class ProviderTests(unittest.TestCase):
    def test_catalog_exposes_selectable_models_for_all_providers(self):
        catalog = provider_catalog()
        self.assertEqual(set(catalog), {"deepseek", "gemini", "claude", "openai"})
        for provider in catalog.values():
            self.assertTrue(provider["models"])
            self.assertTrue(all(item.get("id") and item.get("label") for item in provider["models"]))
        gemini_ids = {item["id"] for item in catalog["gemini"]["models"]}
        self.assertEqual(catalog["gemini"]["models"][0]["id"], "gemini-3.5-flash-lite")
        self.assertIn("gemini-3.8-flash", gemini_ids)
        self.assertIn("gemini-3.6-flash", gemini_ids)
        self.assertIn("gemini-3.1-pro-preview", gemini_ids)
        self.assertNotIn("gemini-2.5-pro", gemini_ids)

    def test_missing_api_key_is_actionable(self):
        with self.assertRaisesRegex(ProviderError, "DeepSeek API key"):
            chat({"provider": "deepseek", "model": "deepseek-chat"}, [])

    def test_langchain_messages_are_normalized_and_response_is_text(self):
        class Response:
            content = "  Provider response  "

        class FakeModel:
            def invoke(self, messages):
                self.messages = messages
                return Response()

        model = FakeModel()
        with patch("rootstrike.providers._build_model", return_value=model):
            answer = chat({"provider": "deepseek"}, [
                {"role": "system", "content": "Instructions"},
                {"role": "user", "content": "Question"},
                {"role": "assistant", "content": "Earlier answer"},
            ])
        self.assertEqual(answer, "Provider response")
        self.assertEqual(model.messages, [
            ("system", "Instructions"),
            ("human", "Question"),
            ("ai", "Earlier answer"),
        ])

    def test_stream_chat_uses_provider_stream_without_collecting_invocation(self):
        class Chunk:
            def __init__(self, content): self.content = content
        class FakeModel:
            def stream(self, messages):
                self.messages = messages
                yield Chunk("first ")
                yield Chunk("second")
        model = FakeModel()
        with patch("rootstrike.providers._build_model", return_value=model):
            chunks = list(stream_chat({"provider": "deepseek"}, [{"role": "user", "content": "Hi"}]))
        self.assertEqual(chunks, ["first ", "second"])
        self.assertEqual(model.messages, [("human", "Hi")])

    def test_openai_credit_exhaustion_has_clear_recovery_message(self):
        class FakeModel:
            def invoke(self, messages):
                raise RuntimeError("Error code: 429 - You have no credits remaining")

        with patch("rootstrike.providers._build_model", return_value=FakeModel()):
            with self.assertRaisesRegex(ProviderError, "Add API billing credits"):
                chat({"provider": "openai", "model": "gpt-5.1"}, [{"role": "user", "content": "Hello"}])


if __name__ == "__main__":
    unittest.main()
