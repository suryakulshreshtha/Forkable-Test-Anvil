"""The structured test-step format shared by the generator, the editor, the engine
and the script exporter.

A test case is a list of steps. Each step is a small JSON object, for example::

    {"action": "goto", "url": "/login"}
    {"action": "fill", "target": {"by": "label", "value": "Username"}, "value": "{{data.username}}"}
    {"action": "click", "target": {"by": "role", "role": "button", "name": "Sign in"}}
    {"action": "assert", "check": "visible", "target": {"by": "role", "role": "heading", "name": "Products"}}

Because targets are structured (role + name, label, placeholder ...) the engine
never has to guess an element from a sentence. See docs/test-case-format.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TARGET_BY = ("role", "label", "placeholder", "text", "alt", "title", "test_id", "css")

# action -> (needs target, required extra fields)
ACTIONS: dict[str, tuple[bool, tuple[str, ...]]] = {
    "goto": (False, ("url",)),
    "click": (True, ()),
    "dblclick": (True, ()),
    "fill": (True, ("value",)),
    "clear": (True, ()),
    "select": (True, ("value",)),
    "check": (True, ()),
    "uncheck": (True, ()),
    "press": (True, ("value",)),
    "hover": (True, ()),
    "wait_for": (True, ()),
    "set_viewport": (False, ("width", "height")),
    "throttle": (False, ("profile",)),
    "assert": (False, ("check",)),
    "manual": (False, ("text",)),
}

# check -> (needs target, needs expected)
CHECKS: dict[str, tuple[bool, bool]] = {
    "status_equals": (False, True),
    "status_in": (False, True),
    "url_contains": (False, True),
    "url_matches": (False, True),
    "url_starts_with": (False, True),
    "is_https": (False, False),
    "title_contains": (False, True),
    "title_matches": (False, True),
    "visible": (True, False),
    "hidden": (True, False),
    "enabled": (True, False),
    "disabled": (True, False),
    "text_contains": (True, True),
    "text_equals": (True, True),
    "value_equals": (True, True),
    "count_equals": (True, True),
    "no_console_errors": (False, False),
    "no_horizontal_scroll": (False, False),
    "load_time_under_ms": (False, True),
}

THROTTLE_PROFILES = {
    # Explicit numbers so results are reproducible. Not named after mobile
    # generations on purpose: these are our own presets, documented in the guide.
    "slow": {"offline": False, "latency": 400, "downloadThroughput": 50_000, "uploadThroughput": 50_000},
    "offline": {"offline": True, "latency": 0, "downloadThroughput": 0, "uploadThroughput": 0},
    "none": {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
}

WAIT_STATES = ("visible", "hidden", "attached", "detached")
PLACEHOLDER = re.compile(r"\{\{\s*(data\.[A-Za-z0-9_]+|base_url)\s*\}\}")
DATA_KEY = re.compile(r"^[a-z][a-z0-9_]{0,59}$")


@dataclass
class SchemaError:
    step: int | None
    message: str

    def as_dict(self) -> dict:
        return {"step": self.step, "message": self.message}


def placeholders_in(value) -> set[str]:
    """Return data keys used as ``{{data.key}}`` anywhere inside *value*."""
    found: set[str] = set()
    if isinstance(value, str):
        for match in PLACEHOLDER.finditer(value):
            name = match.group(1)
            if name.startswith("data."):
                found.add(name[5:])
    elif isinstance(value, dict):
        for inner in value.values():
            found |= placeholders_in(inner)
    elif isinstance(value, list):
        for inner in value:
            found |= placeholders_in(inner)
    return found


def validate_target(target, index: int) -> list[SchemaError]:
    errors: list[SchemaError] = []
    if not isinstance(target, dict):
        return [SchemaError(index, 'target must be an object like {"by": "label", "value": "Email"}')]
    by = target.get("by")
    if by not in TARGET_BY:
        errors.append(SchemaError(index, f"target.by must be one of {', '.join(TARGET_BY)}"))
        return errors
    if by == "role":
        if not isinstance(target.get("role"), str) or not target["role"].strip():
            errors.append(SchemaError(index, "a role target needs a 'role' such as button, link, heading, textbox"))
        if "name" in target and not isinstance(target["name"], str):
            errors.append(SchemaError(index, "target.name must be text"))
    elif not isinstance(target.get("value"), str) or not target["value"].strip():
        errors.append(SchemaError(index, f"a {by} target needs a non-empty 'value'"))
    if "nth" in target and not isinstance(target["nth"], int):
        errors.append(SchemaError(index, "target.nth must be a whole number"))
    if "exact" in target and not isinstance(target["exact"], bool):
        errors.append(SchemaError(index, "target.exact must be true or false"))
    return errors


def validate_step(step, index: int) -> list[SchemaError]:
    if not isinstance(step, dict):
        return [SchemaError(index, "each step must be an object")]
    action = step.get("action")
    if action not in ACTIONS:
        return [SchemaError(index, f"unknown action {action!r}; use one of {', '.join(ACTIONS)}")]
    needs_target, required = ACTIONS[action]
    errors: list[SchemaError] = []
    for name in required:
        if name not in step or step[name] in (None, ""):
            errors.append(SchemaError(index, f"'{action}' needs '{name}'"))
    if needs_target:
        if "target" not in step:
            errors.append(SchemaError(index, f"'{action}' needs a target"))
        else:
            errors += validate_target(step["target"], index)
    if action == "set_viewport":
        for name in ("width", "height"):
            if name in step and (not isinstance(step[name], int) or not 200 <= step[name] <= 4000):
                errors.append(SchemaError(index, f"{name} must be a number between 200 and 4000"))
    if action == "throttle" and step.get("profile") not in THROTTLE_PROFILES:
        errors.append(SchemaError(index, f"profile must be one of {', '.join(THROTTLE_PROFILES)}"))
    if action == "wait_for" and step.get("state", "visible") not in WAIT_STATES:
        errors.append(SchemaError(index, f"state must be one of {', '.join(WAIT_STATES)}"))
    if action == "assert":
        check = step.get("check")
        if check not in CHECKS:
            errors.append(SchemaError(index, f"unknown check {check!r}; use one of {', '.join(CHECKS)}"))
        else:
            check_needs_target, needs_expected = CHECKS[check]
            if check_needs_target:
                if "target" not in step:
                    errors.append(SchemaError(index, f"check '{check}' needs a target"))
                else:
                    errors += validate_target(step["target"], index)
            if needs_expected and step.get("expected") in (None, ""):
                errors.append(SchemaError(index, f"check '{check}' needs 'expected'"))
            errors += _validate_expected(check, step.get("expected"), index)
    return errors


def _validate_expected(check: str, expected, index: int) -> list[SchemaError]:
    if expected is None:
        return []
    if check in {"status_equals", "count_equals", "load_time_under_ms"} and not isinstance(expected, int):
        return [SchemaError(index, f"'{check}' expects a whole number")]
    if check == "status_in" and (not isinstance(expected, list) or not all(isinstance(x, int) for x in expected)):
        return [SchemaError(index, "'status_in' expects a list of numbers, e.g. [200, 304]")]
    if check in {"url_matches", "title_matches"}:
        try:
            re.compile(str(expected))
        except re.error as exc:
            return [SchemaError(index, f"invalid regular expression: {exc}")]
    return []


def validate_steps(steps) -> list[SchemaError]:
    if not isinstance(steps, list):
        return [SchemaError(None, "steps must be a list")]
    errors: list[SchemaError] = []
    for index, step in enumerate(steps):
        errors += validate_step(step, index)
    return errors


def normalize_data_requirements(raw) -> list[dict]:
    """Accept ``["username"]`` or ``[{"key": "password", "secret": true}]`` forms."""
    result: list[dict] = []
    seen: set[str] = set()
    for item in raw or []:
        if isinstance(item, str):
            item = {"key": item}
        if not isinstance(item, dict):
            continue
        key = re.sub(r"[^a-z0-9_]", "_", str(item.get("key", "")).strip().lower())
        if not key or key in seen or not DATA_KEY.match(key):
            continue
        seen.add(key)
        result.append(
            {
                "key": key,
                "secret": bool(item.get("secret", "password" in key or "token" in key)),
                "description": str(item.get("description", ""))[:200],
            }
        )
    return result
