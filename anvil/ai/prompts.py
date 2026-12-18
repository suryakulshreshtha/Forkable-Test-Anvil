"""Prompts for AI-generated test plans. The model must answer in the step format
defined in ``anvil.ai.schema`` and must flag anything it cannot know."""

from __future__ import annotations

import json

from anvil.ai.schema import ACTIONS, CHECKS, TARGET_BY, THROTTLE_PROFILES

SYSTEM_PROMPT = """You are a senior QA engineer writing executable browser test cases.

Return ONE JSON object with this shape:
{
  "plan": {"title": str, "objective": str, "scope": str, "out_of_scope": str, "approach": str, "risks": str},
  "cases": [
    {
      "title": str,                       // what is verified, in plain words
      "category": str,                    // e.g. Smoke, Functional, Authentication, Error handling, Accessibility, Responsive, Performance, Security
      "test_type": "positive" | "negative",
      "priority": "high" | "medium" | "low",
      "preconditions": str,
      "requirement_refs": [str],          // IDs or quotes of the requirements this case covers
      "data_requirements": [{"key": str, "secret": bool, "description": str}],
      "steps": [step, ...],
      "expected_result": str,
      "needs_clarification": bool,
      "clarification_question": str      // required when needs_clarification is true
    }
  ]
}

Step format (JSON objects only):
- actions: %(actions)s
- target: {"by": one of %(target_by)s, ...}
    role targets: {"by": "role", "role": "button", "name": "Sign in"}
    other targets: {"by": "label", "value": "Email"}
- goto: {"action": "goto", "url": "/path"} (relative to the base URL)
- fill/select/press: include "value"; use "{{data.<key>}}" for test data and declare the key in data_requirements
- set_viewport: {"action": "set_viewport", "width": 375, "height": 667}
- throttle: {"action": "throttle", "profile": one of %(profiles)s}
- wait_for: {"action": "wait_for", "target": {...}, "state": "visible"}
- assert: {"action": "assert", "check": one of %(checks)s, "target": {...} when needed, "expected": value when needed}
- manual: {"action": "manual", "text": "..."} only for steps a browser script truly cannot do

Hard rules:
1. Every case must contain at least one assert step that proves its expected result. Never write a case that can only pass.
2. Never use fixed waits or sleeps.
3. Prefer role, label and placeholder targets. Use only element names that appear in the page snapshot when one is given.
4. Never invent test data values. Declare data keys; people fill in the values.
5. For negative tests, assert the specific error, status code or message. If you do not know it, set needs_clarification true and ask.
6. If you cannot know what correct behaviour looks like, set needs_clarification true and ask one precise question instead of guessing.
7. Status checks (status_equals) refer to the most recent page load (goto).
8. Do not repeat the same check in several cases.
"""


def system_prompt() -> str:
    return SYSTEM_PROMPT % {
        "actions": ", ".join(ACTIONS),
        "target_by": ", ".join(TARGET_BY),
        "profiles": ", ".join(THROTTLE_PROFILES),
        "checks": ", ".join(CHECKS),
    }


def user_prompt(
    *,
    base_url: str,
    requirements: str,
    instructions: str,
    knowledge: list[str],
    page_snapshot: str,
    max_cases: int,
) -> str:
    parts = [
        f"Base URL of the app under test: {base_url}",
        f"Write at most {max_cases} test cases.",
    ]
    if instructions.strip():
        parts.append("Instructions from the QA team:\n" + instructions.strip())
    parts.append("Requirements:\n" + (requirements.strip() or "(none given; test what the page shows)"))
    if knowledge:
        parts.append(
            "Relevant knowledge base excerpts (use them for terminology and business rules):\n"
            + "\n---\n".join(knowledge)
        )
    if page_snapshot.strip():
        parts.append(
            "Accessibility snapshot of the live page (use these exact roles and names for targets):\n"
            + page_snapshot.strip()[:12000]
        )
    return "\n\n".join(parts)


def repair_prompt(previous_reply: dict, problems: list[str]) -> str:
    return (
        "Your previous reply had problems. Fix them and return the full JSON object again.\n"
        "Problems:\n- " + "\n- ".join(problems[:30]) + "\n\nPrevious reply:\n" + json.dumps(previous_reply)[:20000]
    )
