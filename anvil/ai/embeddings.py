"""Text embeddings for the knowledge base.

``hashing`` works offline with no model download: words and word pairs are hashed
into a fixed-size vector. It is simple keyword-style matching, good enough for
pulling the right policy or glossary paragraph into a prompt. ``openai`` uses the
OpenAI embeddings API for meaning-based matching.
"""

from __future__ import annotations

import hashlib
import math
import re

import requests
from django.conf import settings

from anvil.ai import policy

DIMENSIONS = 512
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "in",
    "on",
    "for",
    "is",
    "are",
    "be",
    "with",
    "as",
    "at",
    "by",
    "it",
    "this",
    "that",
    "from",
    "should",
    "must",
    "will",
    "can",
}
OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"


def _tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 1]


def _bucket(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % DIMENSIONS, (1.0 if (value >> 63) & 1 else -1.0)


def hashing_embed(text: str) -> list[float]:
    vector = [0.0] * DIMENSIONS
    words = _tokens(text)
    features = words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]
    for feature in features:
        index, sign = _bucket(feature)
        vector[index] += sign
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [round(v / norm, 6) for v in vector]


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def openai_embed(texts: list[str], api_key: str) -> list[list[float]]:
    policy.check_embedding_model("openai", OPENAI_EMBEDDING_MODEL)
    response = requests.post(
        "https://api.openai.com/v1/embeddings",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": OPENAI_EMBEDDING_MODEL, "input": texts},
        timeout=settings.ANVIL["AI_TIMEOUT_SECONDS"],
    )
    if response.status_code >= 400:
        raise RuntimeError(f"OpenAI embeddings returned HTTP {response.status_code}: {response.text[:200]}")
    return [item["embedding"] for item in response.json()["data"]]


def embed_texts(workspace, texts: list[str]) -> tuple[list[list[float]], str]:
    """Embed *texts* with the workspace's chosen provider. Returns (vectors, model label)."""
    from anvil.core.models import Secret, SecretName

    provider = workspace.config.embedding_provider
    if provider == "openai":
        key = Secret.get_value(workspace, SecretName.OPENAI_API_KEY)
        if not key:
            raise RuntimeError("OpenAI embeddings are selected but no OpenAI API key is saved.")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 64):
            vectors += openai_embed(texts[start : start + 64], key)
        return vectors, f"openai:{OPENAI_EMBEDDING_MODEL}"
    return [hashing_embed(t) for t in texts], f"hashing:{DIMENSIONS}"
