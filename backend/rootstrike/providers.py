"""LangChain-backed chat provider registry for supported hosted model vendors."""
from __future__ import annotations

from typing import Any


# Keep model identifiers in one place so the UI can offer valid selections
# without asking users to memorize or type provider-specific IDs.
PROVIDERS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "label": "DeepSeek",
        "models": [{"id": "deepseek-chat", "label": "DeepSeek Chat"}, {"id": "deepseek-reasoner", "label": "DeepSeek Reasoner"}],
    },
    "gemini": {
        "label": "Google Gemini",
        "models": [
            {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite · recommended"},
            {"id": "gemini-3.1-pro-preview", "label": "Gemini 3.1 Pro Preview"},
            {"id": "gemini-3.8-flash", "label": "Gemini 3.8 Flash"},
            {"id": "gemini-3.6-flash", "label": "Gemini 3.6 Flash"},
            {"id": "gemini-3-flash-preview", "label": "Gemini 3 Flash Preview"},
            {"id": "gemini-3.1-flash-lite", "label": "Gemini 3.1 Flash-Lite"},
            {"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen"},
            {"id": "gemini-4-carbon", "label": "Gemini 4 Carbon"},
        ],
    },
    "claude": {
        "label": "Anthropic Claude",
        "models": [{"id": "claude-sonnet-4-6", "label": "Claude Sonnet"}, {"id": "claude-haiku-4-5-20251001", "label": "Claude Haiku"}, {"id": "claude-opus-4-6", "label": "Claude Opus"}],
    },
    "openai": {
        "label": "OpenAI",
        "models": [{"id": "gpt-5.1", "label": "GPT-5.1"}, {"id": "gpt-5.1-mini", "label": "GPT-5.1 mini"}, {"id": "gpt-5.1-nano", "label": "GPT-5.1 nano"}],
    },
}

_PACKAGES = {
    "deepseek": "langchain-deepseek",
    "gemini": "langchain-google-genai",
    "claude": "langchain-anthropic",
    "openai": "langchain-openai",
}


class ProviderError(RuntimeError):
    """A configuration, dependency, or remote model invocation failure."""


def _friendly_request_error(provider: str, model_id: str, error: Exception) -> str:
    detail = str(error)
    normalized = detail.casefold()

    if provider == "openai" and (
        "no credits remaining" in normalized
        or "insufficient_quota" in normalized
        or "billing_hard_limit" in normalized
    ):
        return (
            "OpenAI rejected this request because the API account has no credits available. "
            "Add API billing credits at https://platform.openai.com/settings/organization/billing/ "
            "or choose another configured provider in ROOTSTRIKE Settings. This is an account billing limit."
        )

    if provider == "gemini" and ("not_found" in normalized or "404" in normalized):
        suggestion = "gemini-3.5-flash-lite" if model_id.startswith("gemini-2.5-") else "another model shown in Settings"
        return (
            f"Google Gemini no longer accepts model {model_id}. "
            f"Choose {suggestion} in ROOTSTRIKE Settings and click Apply, then retry. "
            f"Google's response: {detail}"
        )

    return f"{PROVIDERS[provider]['label']} request failed: {detail}"


def provider_catalog() -> dict[str, dict[str, Any]]:
    """Return a copy of the provider/model options exposed to the UI."""
    return {key: {"label": value["label"], "models": list(value["models"])} for key, value in PROVIDERS.items()}


def _build_model(config: dict[str, Any]):
    provider = config.get("provider", "")
    model_id = config.get("model", "")
    api_key = config.get("api_key", "").strip()
    if provider not in PROVIDERS:
        raise ProviderError("Choose a supported AI provider in Settings.")
    if model_id not in {item["id"] for item in PROVIDERS[provider]["models"]}:
        raise ProviderError("Choose a model from the available model list in Settings.")
    if not api_key:
        raise ProviderError(f"Add your {PROVIDERS[provider]['label']} API key in Settings to start chatting.")

    try:
        if provider == "deepseek":
            from langchain_deepseek import ChatDeepSeek
            return ChatDeepSeek(model=model_id, api_key=api_key, timeout=60, max_retries=2)
        if provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(model=model_id, google_api_key=api_key, timeout=60, max_retries=2)
        if provider == "claude":
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(model=model_id, api_key=api_key, timeout=60, max_retries=2)
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=model_id, api_key=api_key, timeout=60, max_retries=2)
    except ImportError as exc:
        package = _PACKAGES[provider]
        raise ProviderError(f"The {PROVIDERS[provider]['label']} integration is unavailable. Reinstall ROOTSTRIKE to restore {package}.") from exc
    except Exception as exc:
        raise ProviderError(f"Could not initialize {PROVIDERS[provider]['label']}: {exc}") from exc


def chat(config: dict[str, Any], messages: list[dict[str, str]], timeout: int = 60) -> str:
    """Invoke a provider-native LangChain chat model with normalized messages."""
    del timeout  # timeout is configured on each provider's LangChain client.
    model = _build_model(config)
    try:
        role_aliases = {"user": "human", "assistant": "ai"}
        response = model.invoke([(role_aliases.get(item["role"], item["role"]), item["content"]) for item in messages])
    except Exception as exc:
        raise ProviderError(_friendly_request_error(config["provider"], config["model"], exc)) from exc
    content = response.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"]
        text = "\n".join(part for part in parts if part).strip()
        if text:
            return text
    raise ProviderError("The selected model returned an empty or unsupported response.")


def stream_chat(config: dict[str, Any], messages: list[dict[str, str]]):
    """Yield genuine incremental text chunks from the selected LangChain model."""
    model = _build_model(config)
    role_aliases = {"user": "human", "assistant": "ai"}
    normalized = [(role_aliases.get(item["role"], item["role"]), item["content"]) for item in messages]
    try:
        for chunk in model.stream(normalized):
            content = getattr(chunk, "content", "")
            if isinstance(content, str):
                if content:
                    yield content
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                        yield str(part["text"])
    except Exception as exc:
        raise ProviderError(_friendly_request_error(config["provider"], config["model"], exc)) from exc
