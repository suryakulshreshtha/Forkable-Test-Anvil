"""The quality gate: real browser runs against the demo shop.

On the healthy shop every approved case must pass. With the 5 planted bugs on,
exactly the cases built to catch them must fail, with the right failure kind.
That proves there are no false passes and no false failures on known answers.
"""

import pytest

from anvil.execution.engine import CaseSpec, Engine, EngineOptions

pytestmark = pytest.mark.browser

DATA = {"username": "demo_user", "password": "demo-pass-123", "wrong_password": "not-the-password"}


def options(url, tmp_path, channel, **extra):
    return EngineOptions(
        base_url=url,
        evidence_dir=tmp_path,
        channel=channel,
        assert_timeout_ms=2500,
        action_timeout_ms=3000,
        navigation_timeout_ms=15000,
        **extra,
    )


def specs(demo_cases):
    return [CaseSpec(c["key"], c["title"], c["steps"], DATA, {"password"}) for c in demo_cases]


def test_healthy_site_every_case_passes(demo_site, demo_cases, tmp_path, channel):
    with Engine(options(demo_site, tmp_path, channel)) as engine:
        outcomes = {spec.key: engine.run_case(spec) for spec in specs(demo_cases)}
    failures = {k: (o.status, o.message) for k, o in outcomes.items() if o.status != "passed"}
    assert failures == {}
    assert all(not o.screenshot for o in outcomes.values()), "no evidence is kept for passing cases"


def test_buggy_site_each_planted_bug_is_caught(buggy_site, demo_cases, tmp_path, channel):
    with Engine(options(buggy_site, tmp_path, channel)) as engine:
        outcomes = {spec.key: engine.run_case(spec) for spec in specs(demo_cases)}
    expected_failures = {c["key"] for c in demo_cases if c["catches"]}
    actual_failures = {k for k, o in outcomes.items() if o.status == "failed"}
    assert actual_failures == expected_failures
    for key in expected_failures:
        outcome = outcomes[key]
        assert outcome.failure_kind == "assertion", (key, outcome.failure_kind, outcome.message)
        assert outcome.screenshot and outcome.message
    assert "got 200" in outcomes["TC-002"].message  # soft 404 is caught by a real status check
    assert "console error" in outcomes["TC-003"].message
    assert "scrolls sideways" in outcomes["TC-004"].message


def test_secrets_never_appear_in_logs_and_secret_cases_are_not_traced(buggy_site, demo_cases, tmp_path, channel):
    login = next(c for c in demo_cases if c["key"] == "TC-006")
    with Engine(options(buggy_site, tmp_path, channel)) as engine:
        outcome = engine.run_case(CaseSpec("TC-006", login["title"], login["steps"], DATA, {"password"}))
    assert outcome.status == "failed"
    everything = " ".join([outcome.message, *outcome.console, *(s.description for s in outcome.steps)])
    assert "demo-pass-123" not in everything
    assert outcome.trace == ""


def test_missing_data_blocks_instead_of_failing(demo_site, demo_cases, tmp_path, channel):
    login = next(c for c in demo_cases if c["key"] == "TC-006")
    with Engine(options(demo_site, tmp_path, channel)) as engine:
        outcome = engine.run_case(CaseSpec("TC-006", "x", login["steps"], {"username": "demo_user"}))
    assert (outcome.status, outcome.failure_kind) == ("blocked", "data")
    assert "password" in outcome.message


def test_manual_steps_block_the_automated_run(demo_site, tmp_path, channel):
    steps = [{"action": "manual", "text": "Ask a colleague"}, {"action": "assert", "check": "no_console_errors"}]
    with Engine(options(demo_site, tmp_path, channel)) as engine:
        outcome = engine.run_case(CaseSpec("TC-M", "manual", steps))
    assert (outcome.status, outcome.failure_kind) == ("blocked", "manual")


def test_ambiguous_or_missing_targets_are_locator_failures(demo_site, tmp_path, channel):
    ambiguous = [
        {"action": "goto", "url": "/"},
        {"action": "click", "target": {"by": "role", "role": "link", "name": "Sign in"}},
    ]
    missing = [
        {"action": "goto", "url": "/login"},
        {"action": "click", "target": {"by": "role", "role": "button", "name": "Register"}},
    ]
    with Engine(options(demo_site, tmp_path, channel)) as engine:
        first = engine.run_case(CaseSpec("TC-A", "ambiguous", ambiguous))
        second = engine.run_case(CaseSpec("TC-B", "missing", missing))
    assert (first.status, first.failure_kind) == ("failed", "locator") and "More than one element" in first.message
    assert (second.status, second.failure_kind) == ("failed", "locator") and 'button "Register"' in second.message


def test_hosts_outside_the_allow_list_are_blocked(demo_site, tmp_path, channel):
    steps = [
        {"action": "goto", "url": "https://example.org/"},
        {"action": "assert", "check": "status_equals", "expected": 200},
    ]
    with Engine(options(demo_site, tmp_path, channel, allowed_hosts={"127.0.0.1"})) as engine:
        outcome = engine.run_case(CaseSpec("TC-H", "host", steps))
    assert (outcome.status, outcome.failure_kind) == ("blocked", "policy")


def test_probe_returns_an_accessibility_snapshot(demo_site, tmp_path, channel):
    with Engine(options(demo_site, tmp_path, channel)) as engine:
        page = engine.probe(demo_site + "/login")
    assert page["status"] == 200
    assert 'textbox "Password"' in page["snapshot"] and 'button "Sign in"' in page["snapshot"]


SIGN_IN = [
    {"action": "goto", "url": "/login"},
    {"action": "fill", "target": {"by": "label", "value": "Username"}, "value": "{{data.username}}"},
    {"action": "fill", "target": {"by": "label", "value": "Password"}, "value": "{{data.password}}"},
    {"action": "click", "target": {"by": "role", "role": "button", "name": "Sign in"}},
    {"action": "assert", "check": "url_contains", "expected": "/products"},
]
PRODUCTS_WITHOUT_SIGNING_IN = [
    {"action": "goto", "url": "/products"},
    {"action": "assert", "check": "url_contains", "expected": "/products"},
]


@pytest.mark.parametrize("keep_session, expected", [(False, "failed"), (True, "passed")])
def test_keep_session_carries_the_sign_in_to_the_next_case(demo_site, tmp_path, channel, keep_session, expected):
    with Engine(options(demo_site, tmp_path, channel, keep_session=keep_session)) as engine:
        first = engine.run_case(CaseSpec("TC-A", "Sign in", SIGN_IN, DATA, {"password"}))
        second = engine.run_case(CaseSpec("TC-B", "Products", PRODUCTS_WITHOUT_SIGNING_IN, DATA, set()))
    assert first.status == "passed", first.message
    assert second.status == expected, second.message
