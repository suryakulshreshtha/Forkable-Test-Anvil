from anvil.ai.linter import has_errors, lint_case
from anvil.ai.schema import normalize_data_requirements, placeholders_in, validate_step


def codes(case):
    return {issue.code for issue in lint_case(case)}


GOOD = {
    "test_type": "positive",
    "expected_result": "Heading is visible",
    "data_requirements": [],
    "steps": [
        {"action": "goto", "url": "/"},
        {"action": "assert", "check": "visible", "target": {"by": "role", "role": "heading", "name": "Hi"}},
    ],
}


def test_clean_case_has_no_issues():
    assert lint_case(GOOD) == []


def test_case_without_any_check_is_an_error():
    case = {**GOOD, "steps": [{"action": "goto", "url": "/"}]}
    assert "L001" in codes(case)
    assert has_errors(lint_case(case))


def test_fixed_wait_is_rejected():
    case = {**GOOD, "steps": GOOD["steps"] + [{"action": "goto", "url": "/", "wait_ms": 1000}]}
    assert "L003" in codes(case)


def test_undeclared_data_placeholder_is_rejected():
    steps = [
        {"action": "goto", "url": "/"},
        {"action": "fill", "target": {"by": "label", "value": "Email"}, "value": "{{data.email}}"},
        GOOD["steps"][1],
    ]
    assert "L004" in codes({**GOOD, "steps": steps})
    declared = {**GOOD, "steps": steps, "data_requirements": [{"key": "email"}]}
    assert "L004" not in codes(declared)


def test_status_check_needs_a_page_load_first():
    case = {**GOOD, "steps": [{"action": "assert", "check": "status_equals", "expected": 200}]}
    assert "L007" in codes(case)


def test_negative_case_must_check_a_specific_error():
    case = {
        **GOOD,
        "test_type": "negative",
        "steps": [{"action": "goto", "url": "/"}, {"action": "assert", "check": "no_console_errors"}],
    }
    assert "L008" in codes(case)


def test_missing_expected_result_is_an_error():
    assert "L006" in codes({**GOOD, "expected_result": " "})


def test_css_selector_is_only_a_warning():
    case = {
        **GOOD,
        "steps": [
            {"action": "goto", "url": "/"},
            {"action": "assert", "check": "visible", "target": {"by": "css", "value": "#x"}},
        ],
    }
    issues = lint_case(case)
    assert [i.code for i in issues] == ["L009"]
    assert not has_errors(issues)


def test_sentence_as_target_is_not_valid_schema():
    step = {"action": "click", "target": "into the Username field and type a value"}
    assert validate_step(step, 0)


def test_unknown_check_and_bad_regex_are_reported():
    assert validate_step({"action": "assert", "check": "looks_ok"}, 0)
    assert validate_step({"action": "assert", "check": "url_matches", "expected": "(["}, 0)


def test_placeholders_and_data_requirements():
    assert placeholders_in([{"value": "{{data.user}} and {{ data.pass }}"}]) == {"user", "pass"}
    reqs = normalize_data_requirements(["Username", {"key": "password"}, {"key": "password"}])
    assert reqs == [
        {"key": "username", "secret": False, "description": ""},
        {"key": "password", "secret": True, "description": ""},
    ]
