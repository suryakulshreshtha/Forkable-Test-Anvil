"""Which AI models may be used.

Two layers:

1. A **deny-list** of model families that come from companies based in China.
   It applies to every provider, including OpenAI-compatible hosts that also serve
   third-party models.
2. A per-provider **allow-list** of model ID patterns. A model that matches neither
   list is refused, so a new model has to be added here on purpose.

See SUPPLY-CHAIN.md for the reasoning and sources.
"""

from __future__ import annotations

import re


class PolicyError(ValueError):
    pass


DENIED_MODEL_PATTERNS: dict[str, str] = {
    r"qwen": "Qwen models (Alibaba Cloud)",
    r"kimi|moonshot": "Kimi models (Moonshot AI)",
    r"minimax": "MiniMax models",
    r"deepseek": "DeepSeek models",
    r"\bglm|zhipu|chatglm": "GLM models (Zhipu AI)",
    r"baichuan": "Baichuan models",
    r"ernie|wenxin": "ERNIE models (Baidu)",
    r"doubao|seed-oss|bytedance": "Doubao / Seed models (ByteDance)",
    r"hunyuan": "Hunyuan models (Tencent)",
    r"(^|/)yi-|01-ai": "Yi models (01.AI)",
    r"internlm": "InternLM models (Shanghai AI Laboratory)",
    r"\bbge\b|baai": "BGE models (Beijing Academy of Artificial Intelligence)",
    r"step-\d|stepfun": "Step models (StepFun)",
    r"spark|iflytek": "Spark models (iFlytek)",
}

ALLOWED_MODEL_PATTERNS: dict[str, list[str]] = {
    "openai": [r"^gpt-", r"^o\d", r"^chatgpt-"],
    "anthropic": [r"^claude-"],
    "groq": [r"^openai/gpt-oss-", r"^llama-3", r"^meta-llama/llama-"],
    # Azure deployments have custom names, so the underlying model ID is checked.
    "azure_openai": [r"^gpt-", r"^o\d"],
}

EMBEDDING_MODELS = {"openai": [r"^text-embedding-3-(small|large)$"]}


def denied_reason(model_id: str) -> str | None:
    lowered = (model_id or "").lower()
    for pattern, label in DENIED_MODEL_PATTERNS.items():
        if re.search(pattern, lowered):
            return label
    return None


def check_model(provider: str, model_id: str) -> None:
    """Raise PolicyError if *model_id* may not be used with *provider*."""
    if provider == "rules":
        return
    if not model_id:
        raise PolicyError("Choose a model ID in Settings > AI provider.")
    reason = denied_reason(model_id)
    if reason:
        raise PolicyError(f"{model_id!r} is blocked by the supply-chain policy: {reason}.")
    patterns = ALLOWED_MODEL_PATTERNS.get(provider)
    if patterns is None:
        raise PolicyError(f"Unknown AI provider {provider!r}.")
    if not any(re.search(p, model_id.lower()) for p in patterns):
        allowed = ", ".join(p.strip("^") for p in patterns)
        raise PolicyError(f"{model_id!r} is not on the approved list for {provider}. Approved prefixes: {allowed}.")


def check_embedding_model(provider: str, model_id: str) -> None:
    if provider == "hashing":
        return
    reason = denied_reason(model_id)
    if reason:
        raise PolicyError(f"{model_id!r} is blocked by the supply-chain policy: {reason}.")
    patterns = EMBEDDING_MODELS.get(provider, [])
    if not any(re.search(p, model_id) for p in patterns):
        raise PolicyError(f"{model_id!r} is not an approved embedding model for {provider}.")
