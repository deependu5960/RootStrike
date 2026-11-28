import unittest
from unittest.mock import patch

from rootstrike.providers import ProviderError, chat, provider_catalog


class ProviderTests(unittest.TestCase):
    def test_catalog_exposes_selectable_models_for_all_providers(self):
        catalog = provider_catalog()
        self.assertEqual(set(catalog), {"deepseek", "gemini", "claude", "openai"})
        for provider in catalog.values():
            self.assertTrue(provider["models"])
            self.assertTrue(all(item.get("id") and item.get("label") for item in provider["models"]))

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


if __name__ == "__main__":
    unittest.main()
