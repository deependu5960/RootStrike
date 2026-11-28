"""Small OpenAI-compatible chat client using only Python's standard library."""
from __future__ import annotations
import json
import urllib.error
import urllib.request

class ProviderError(RuntimeError):
    pass

def chat(config: dict, messages: list[dict], timeout: int = 60) -> str:
    endpoint = config.get("base_url", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    model = config.get("model", "").strip()
    key = config.get("api_key", "").strip()
    if not model or not key:
        raise ProviderError("Configure a model and API key in Settings to enable LLM responses.")
    body = json.dumps({"model": model, "messages": messages, "temperature": 0.3}).encode()
    req = urllib.request.Request(endpoint, body, {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read())
        return data["choices"][0]["message"]["content"]
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError) as exc:
        raise ProviderError(f"LLM request failed: {exc}") from exc
