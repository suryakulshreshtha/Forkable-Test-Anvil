"""Quality rules every test case must pass before it can be approved and run.

Each rule exists because of a real failure mode seen in AI-generated tests:
false passes (no real assertion), fixed sleeps, sentences used as locators,
invented test data and blanket "expect an error" logic for negative tests.
Rules with severity "error" block approval; "warning" rules are advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from anvil.ai.schema import CHECKS, placeholders_in, validate_steps

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str
    message: str
    step: int | None = None

    def as_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity, "message": self.message, "step": self.step}


RULES = {
    "L000": "Steps must follow the step format",
    "L001": "At least one real check (assert step) is required",
    "L003": "Fixed waits are not allowed; wait for a condition instead",
    "L004": "Every {{data.x}} placeholder must be declared in data requirements",
    "L005": "Manual steps make a case manual-only",
    "L006": "An expected result must be written",
    "L007": "A status check needs a page load before it",
    "L008": "Negative tests must check the error the user should see",
    "L009": "Prefer role, label or placeholder targets over CSS selectors",
    "L010": "The last step should be a check, so the case ends by proving something",
}


def lint_case(case: dict) -> list[Issue]:
    issues: list[Issue] = []
    steps = case.get("steps") or []

    for error in validate_steps(steps):
        issues.append(Issue("L000", ERROR, error.message, error.step))
    if any(issue.code == "L000" for issue in issues):
        return issues

    asserts = [i for i, s in enumerate(steps) if s.get("action") == "assert"]
    if not asserts:
        issues.append(
            Issue("L001", ERROR, "This case never checks anything, so it could only ever pass. Add an assert step.")
        )

    for index, step in enumerate(steps):
        if step.get("action") == "manual":
            issues.append(
                Issue(
                    "L005",
                    WARNING,
                    "This step must be done by a person, so the case runs from the manual runner only.",
                    index,
                )
            )
        if step.get("action") == "wait_for" and "target" not in step:
            issues.append(Issue("L003", ERROR, "wait_for must wait for an element, not a time.", index))
        if "sleep" in step or "timeout_ms" in step or "wait_ms" in step:
            issues.append(Issue("L003", ERROR, "Fixed waits are not allowed. Use wait_for or a check.", index))
        target = step.get("target") or {}
        if target.get("by") == "css":
            issues.append(
                Issue("L009", WARNING, "CSS selectors break easily. Use role, label or placeholder if you can.", index)
            )

    declared = {item["key"] for item in case.get("data_requirements") or [] if isinstance(item, dict)}
    used = placeholders_in(steps)
    for key in sorted(used - declared):
        issues.append(
            Issue("L004", ERROR, f"Step uses {{{{data.{key}}}}} but '{key}' is not listed in data requirements.")
        )

    if not str(case.get("expected_result", "")).strip():
        issues.append(Issue("L006", ERROR, "Write the expected result in plain words."))

    seen_goto = False
    for index, step in enumerate(steps):
        if step.get("action") == "goto":
            seen_goto = True
        if step.get("action") == "assert" and step.get("check") in {"status_equals", "status_in"} and not seen_goto:
            issues.append(Issue("L007", ERROR, "A status check needs a goto step before it.", index))

    if case.get("test_type") == "negative" and asserts:
        meaningful = {
            "visible",
            "text_contains",
            "text_equals",
            "status_equals",
            "status_in",
            "url_contains",
            "url_matches",
            "url_starts_with",
            "hidden",
            "disabled",
            "value_equals",
        }
        if not any(steps[i].get("check") in meaningful for i in asserts):
            issues.append(
                Issue(
                    "L008",
                    ERROR,
                    "A negative test must check the specific error, status or message the user should get.",
                )
            )

    if steps and steps[-1].get("action") not in {"assert", "manual"}:
        issues.append(Issue("L010", WARNING, "End the case with a check so it proves its expected result."))

    return issues


def has_errors(issues: list[Issue]) -> bool:
    return any(issue.severity == ERROR for issue in issues)


def known_checks() -> list[str]:
    return list(CHECKS)
