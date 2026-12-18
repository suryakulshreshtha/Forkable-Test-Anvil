"""Talk to AI providers over their plain HTTPS APIs.

No vendor SDKs are used: each provider is a few lines of ``requests`` code, which
keeps the dependency list short and easy to audit. Every call checks the model
against ``anvil.ai.policy`` first.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import requests
from django.conf import settings

from anvil.ai import policy


class ProviderError(RuntimeError):
    pass


@dataclass
class ProviderConfig:
    provider: str
    model: str
    api_key: str = ""
    azure_endpoint: str = ""
    azure_deployment: str = ""
    azure_api_version: str = "2024-10-21"


def _timeout() -> int:
    return settings.ANVIL["AI_TIMEOUT_SECONDS"]


def extract_json(text: str) -> dict:
    """Parse the first JSON object in *text* (tolerates ```json fences)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ProviderError("The AI reply did not contain a JSON object.")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderError(f"The AI reply was not valid JSON: {exc}") from exc


def _raise_for(response: requests.Response, provider: str) -> None:
    if response.status_code < 400:
        return
    try:
        detail = response.json()
        message = detail.get("error", {}).get("message") if isinstance(detail.get("error"), dict) else str(detail)
    except ValueError:
        message = response.text[:300]
    raise ProviderError(f"{provider} returned HTTP {response.status_code}: {message}")


class LLMClient:
    label = "base"

    def __init__(self, config: ProviderConfig):
        self.config = config
        policy.check_model(config.provider, config.model)

    def complete_json(self, system: str, user: str, max_tokens: int = 8000) -> dict:
        raise NotImplementedError


class OpenAICompatibleClient(LLMClient):
    """OpenAI Chat Completions, also used for Groq's OpenAI-compatible endpoint."""

    base_url = "https://api.openai.com/v1"
    label = "OpenAI"

    def _url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.config.api_key}", "Content-Type": "application/json"}

    def _body(self, system: str, user: str, max_tokens: int) -> dict:
        return {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": max_tokens,
        }

    def complete_json(self, system: str, user: str, max_tokens: int = 8000) -> dict:
        if not self.config.api_key:
            raise ProviderError(f"No {self.label} API key saved. Add it in Settings.")
        try:
            response = requests.post(
                self._url(), headers=self._headers(), json=self._body(system, user, max_tokens), timeout=_timeout()
            )
        except requests.RequestException as exc:
            raise ProviderError(f"Could not reach {self.label}: {exc}") from exc
        _raise_for(response, self.label)
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Unexpected {self.label} reply shape.") from exc
        return extract_json(content or "")


class GroqClient(OpenAICompatibleClient):
    base_url = "https://api.groq.com/openai/v1"
    label = "Groq"

    def _body(self, system: str, user: str, max_tokens: int) -> dict:
        body = super()._body(system, user, max_tokens)
        body["max_tokens"] = body.pop("max_completion_tokens")
        return body


class AzureOpenAIClient(OpenAICompatibleClient):
    label = "Azure OpenAI"

    def _url(self) -> str:
        endpoint = self.config.azure_endpoint.rstrip("/")
        if not endpoint or not self.config.azure_deployment:
            raise ProviderError("Set the Azure endpoint and deployment name in Settings.")
        return (
            f"{endpoint}/openai/deployments/{self.config.azure_deployment}/chat/completions"
            f"?api-version={self.config.azure_api_version}"
        )

    def _headers(self) -> dict:
        return {"api-key": self.config.api_key, "Content-Type": "application/json"}

    def _body(self, system: str, user: str, max_tokens: int) -> dict:
        body = super()._body(system, user, max_tokens)
        body.pop("model")
        return body


class AnthropicClient(LLMClient):
    label = "Anthropic"
    url = "https://api.anthropic.com/v1/messages"

    def complete_json(self, system: str, user: str, max_tokens: int = 8000) -> dict:
        if not self.config.api_key:
            raise ProviderError("No Anthropic API key saved. Add it in Settings.")
        body = {
            "model": self.config.model,
            "max_tokens": max_tokens,
            "system": system + "\nReply with a single JSON object and nothing else.",
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        try:
            response = requests.post(self.url, headers=headers, json=body, timeout=_timeout())
        except requests.RequestException as exc:
            raise ProviderError(f"Could not reach Anthropic: {exc}") from exc
        _raise_for(response, self.label)
        data = response.json()
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
        return extract_json(text)


CLIENTS = {
    "openai": OpenAICompatibleClient,
    "groq": GroqClient,
    "azure_openai": AzureOpenAIClient,
    "anthropic": AnthropicClient,
}


def build_client(config: ProviderConfig) -> LLMClient:
    try:
        cls = CLIENTS[config.provider]
    except KeyError as exc:
        raise ProviderError(f"Unknown AI provider {config.provider!r}") from exc
    return cls(config)


def config_for_workspace(workspace) -> ProviderConfig:
    from anvil.core.models import Secret, SecretName

    cfg = workspace.config
    key_name = {
        "openai": SecretName.OPENAI_API_KEY,
        "groq": SecretName.GROQ_API_KEY,
        "azure_openai": SecretName.AZURE_OPENAI_API_KEY,
        "anthropic": SecretName.ANTHROPIC_API_KEY,
    }.get(cfg.ai_provider)
    return ProviderConfig(
        provider=cfg.ai_provider,
        model=cfg.ai_model,
        api_key=Secret.get_value(workspace, key_name) if key_name else "",
        azure_endpoint=cfg.azure_endpoint,
        azure_deployment=cfg.azure_deployment,
        azure_api_version=cfg.azure_api_version or "2024-10-21",
    )


def check_connection(config: ProviderConfig) -> str:
    """Make one tiny call and return a short success message (raises on failure)."""
    client = build_client(config)
    reply = client.complete_json(
        "You are a connection test.", 'Reply with exactly this JSON: {"ok": true}', max_tokens=50
    )
    if reply.get("ok") is not True:
        raise ProviderError(f"Unexpected reply: {reply}")
    return f"{client.label} answered with model {config.model}."
