"""Logging filter that hides anything that looks like a credential."""

from __future__ import annotations

import logging
import re

_PATTERNS = [
    # Authorization headers and bearer tokens
    re.compile(r"(?i)(authorization\s*[:=]\s*)(basic|bearer)\s+[A-Za-z0-9._~+/=-]+"),
    # key=value pairs for common secret names
    re.compile(r"(?i)((?:api[_-]?key|token|password|passwd|secret|pat)\s*[:=]\s*)['\"]?[^\s'\",]+"),
    # OpenAI / Anthropic / Groq style keys
    re.compile(r"\b(sk-[A-Za-z0-9_-]{8,}|sk-ant-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{8,})"),
]


def mask_secrets(text: str) -> str:
    masked = _PATTERNS[0].sub(r"\1\2 ****", text)
    masked = _PATTERNS[1].sub(r"\1****", masked)
    masked = _PATTERNS[2].sub("****", masked)
    return masked


class MaskSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - never break logging
            return True
        masked = mask_secrets(message)
        if masked != message:
            record.msg = masked
            record.args = ()
        return True
