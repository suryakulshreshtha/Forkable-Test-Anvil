from __future__ import annotations

import json

from django import template
from django.utils.html import format_html

register = template.Library()

BADGES = {
    # case status
    "draft": ("neutral", "📝"),
    "needs_clarification": ("warn", "❓"),
    "approved": ("good", "✅"),
    "rejected": ("muted", "🚫"),
    # result status
    "passed": ("good", "✅"),
    "failed": ("bad", "❌"),
    "blocked": ("warn", "⛔"),
    "error": ("bad", "⚠️"),
    "skipped": ("muted", "⏭"),
    # run / plan / job status
    "queued": ("neutral", "⏳"),
    "running": ("info", "🔄"),
    "finished": ("good", "🏁"),
    "generating": ("info", "🔄"),
    "ready": ("good", "✅"),
    "done": ("good", "✅"),
    # step status
    "ok": ("good", "✓"),
}


@register.simple_tag
def badge(status: str, label: str = "") -> str:
    tone, icon = BADGES.get(status or "", ("neutral", ""))
    text = label or (status or "").replace("_", " ").capitalize()
    return format_html('<span class="badge badge-{}">{} {}</span>', tone, icon, text)


@register.filter
def pretty_json(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def ms(value) -> str:
    try:
        value = int(value)
    except (TypeError, ValueError):
        return "—"
    return f"{value / 1000:.1f}s" if value >= 1000 else f"{value} ms"
