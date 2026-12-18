import json

import pytest

from anvil.ai import providers
from anvil.ai.policy import PolicyError, check_model, denied_reason


@pytest.mark.parametrize(
    "model",
    [
        "qwen/qwen3-32b",
        "moonshotai/kimi-k2-instruct",
        "deepseek-r1-distill-llama-70b",
        "minimaxai/minimax-m2.5",
        "glm-4.6",
        "BAAI/bge-small-en",
    ],
)
def test_china_origin_models_are_denied_everywhere(model):
    assert denied_reason(model)
    for provider in ("openai", "groq", "anthropic", "azure_openai"):
        with pytest.raises(PolicyError):
            check_model(provider, model)


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("openai", "gpt-4.1"),
        ("openai", "o4-mini"),
        ("anthropic", "claude-sonnet-4-5"),
        ("groq", "openai/gpt-oss-120b"),
        ("groq", "llama-3.3-70b-versatile"),
        ("azure_openai", "gpt-4o"),
    ],
)
def test_approved_models_pass(provider, model):
    check_model(provider, model)


def test_unknown_model_is_refused_until_reviewed():
    with pytest.raises(PolicyError, match="not on the approved list"):
        check_model("groq", "some-new-model")


def test_policy_runs_before_any_network_call(monkeypatch):
    called = []
    monkeypatch.setattr(providers.requests, "post", lambda *a, **k: called.append(1))
    with pytest.raises(PolicyError):
        providers.build_client(providers.ProviderConfig(provider="groq", model="qwen/qwen3-32b", api_key="x"))
    assert called == []


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


def test_openai_request_shape_and_json_parsing(monkeypatch, settings):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, body=json)
        return FakeResponse({"choices": [{"message": {"content": '```json\n{"cases": [1]}\n```'}}]})

    monkeypatch.setattr(providers.requests, "post", fake_post)
    client = providers.build_client(providers.ProviderConfig("openai", "gpt-4.1", api_key="sk-test"))
    assert client.complete_json("sys", "user") == {"cases": [1]}
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer sk-test"
    assert seen["body"]["response_format"] == {"type": "json_object"}


def test_groq_uses_openai_compatible_endpoint(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        providers.requests,
        "post",
        lambda url, **k: (
            seen.update(url=url, body=k["json"]) or FakeResponse({"choices": [{"message": {"content": "{}"}}]})
        ),
    )
    providers.build_client(providers.ProviderConfig("groq", "openai/gpt-oss-120b", api_key="gsk")).complete_json(
        "s", "u"
    )
    assert seen["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert "max_tokens" in seen["body"]


def test_azure_url_and_header(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        providers.requests,
        "post",
        lambda url, headers, **k: (
            seen.update(url=url, headers=headers) or FakeResponse({"choices": [{"message": {"content": "{}"}}]})
        ),
    )
    config = providers.ProviderConfig(
        "azure_openai",
        "gpt-4o",
        api_key="az",
        azure_endpoint="https://r.openai.azure.com/",
        azure_deployment="qa",
        azure_api_version="2024-10-21",
    )
    providers.build_client(config).complete_json("s", "u")
    assert seen["url"] == "https://r.openai.azure.com/openai/deployments/qa/chat/completions?api-version=2024-10-21"
    assert seen["headers"]["api-key"] == "az"


def test_anthropic_request_and_error(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, body=json)
        return FakeResponse({"content": [{"type": "text", "text": 'Sure: {"ok": true}'}]})

    monkeypatch.setattr(providers.requests, "post", fake_post)
    client = providers.build_client(providers.ProviderConfig("anthropic", "claude-sonnet-4-5", api_key="k"))
    assert client.complete_json("s", "u") == {"ok": True}
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["anthropic-version"] == "2023-06-01"

    monkeypatch.setattr(
        providers.requests, "post", lambda *a, **k: FakeResponse({"error": {"message": "bad key"}}, status=401)
    )
    with pytest.raises(providers.ProviderError, match="401"):
        client.complete_json("s", "u")
