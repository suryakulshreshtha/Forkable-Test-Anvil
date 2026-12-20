"""Export approved cases as a standalone pytest + Playwright file.

The exported file needs only ``pytest`` and ``playwright`` and can run in any CI
pipeline. Test data comes from environment variables named ``ANVIL_DATA_<KEY>``,
so secrets are never written into the file.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from anvil.ai.schema import PLACEHOLDER, THROTTLE_PROFILES
from anvil.execution.engine import describe_step

HEADER = '''"""Browser tests exported from Forkable-Test-Anvil.

Plan: {plan_title}
Exported: {exported}

Run them:
    pip install pytest playwright
    playwright install chromium
    ANVIL_BASE_URL={base_url_doc} pytest {filename} -v

Test data is read from environment variables, for example ANVIL_DATA_USERNAME.
"""

import os
import re

import pytest
from playwright.sync_api import Error, expect, sync_playwright

BASE_URL = os.environ.get("ANVIL_BASE_URL", {base_url!r}).rstrip("/")
CHANNEL = os.environ.get("ANVIL_BROWSER_CHANNEL", "")
THROTTLE = {throttle!r}


def data(key):
    value = os.environ.get("ANVIL_DATA_" + key.upper())
    if not value:
        pytest.skip(f"Set ANVIL_DATA_{{key.upper()}} to run this test")
    return value


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        launch = {{"headless": os.environ.get("ANVIL_HEADED") != "1"}}
        if CHANNEL:
            launch["channel"] = CHANNEL
        browser = playwright.chromium.launch(**launch)
        yield browser
        browser.close()


@pytest.fixture()
def session(browser):
    context = browser.new_context(viewport={{"width": 1280, "height": 800}})
    page = context.new_page()
    state = {{"response": None, "console": []}}
    page.on("console", lambda m: state["console"].append(f"[{{m.type}}] {{m.text}}"))
    page.on("pageerror", lambda e: state["console"].append(f"[pageerror] {{e}}"))

    def on_response(response):
        if response.request.is_navigation_request() and response.frame == page.main_frame:
            state["response"] = response

    page.on("response", on_response)
    yield page, context, state
    context.close()


def goto(page, state, url):
    if not re.match(r"^https?://", url):
        url = BASE_URL + "/" + url.lstrip("/")
    state["response"] = None
    try:
        response = page.goto(url, wait_until="load")
        if response is not None:
            state["response"] = response
    except Error as exc:
        if "ERR_HTTP_RESPONSE_CODE_FAILURE" not in str(exc) or state["response"] is None:
            raise


def status(state):
    assert state["response"] is not None, "No page load was recorded"
    return state["response"].status
'''


def _one_line(text) -> str:
    """Text for a ``#`` comment: every line break becomes a space.

    Step values, targets and descriptions come from people, AI output and ingested
    requirements. A newline inside a comment would end it, and whatever followed would
    run as code when the exported file is executed in someone's CI.
    """
    return " ".join(str(text).splitlines())


def _docstring_text(text) -> str:
    """Text that is safe inside a triple-quoted docstring.

    Backslashes are doubled so they cannot form escapes or swallow the closing quotes,
    and double quotes become single quotes so the text can never close the docstring
    and continue as code.
    """
    return str(text).replace("\\", "\\\\").replace(chr(34), chr(39))


def _py_value(value: str) -> str:
    """Python expression for a step value, replacing {{data.x}} and {{base_url}}."""
    if not isinstance(value, str):
        return repr(value)
    parts: list[str] = []
    last = 0
    for match in PLACEHOLDER.finditer(value):
        if match.start() > last:
            parts.append(repr(value[last : match.start()]))
        name = match.group(1)
        parts.append("BASE_URL" if name == "base_url" else f"data({name[5:]!r})")
        last = match.end()
    if last < len(value):
        parts.append(repr(value[last:]))
    return " + ".join(parts) if parts else "''"


def _locator(target: dict) -> str:
    by = target["by"]
    exact = ", exact=True" if target.get("exact") else ""
    if by == "role":
        name = f", name={target['name']!r}" if target.get("name") else ""
        code = f"page.get_by_role({target['role']!r}{name}{exact})"
    elif by == "test_id":
        code = f"page.get_by_test_id({target['value']!r})"
    elif by == "css":
        code = f"page.locator({target['value']!r})"
    else:
        method = {
            "label": "get_by_label",
            "placeholder": "get_by_placeholder",
            "text": "get_by_text",
            "alt": "get_by_alt_text",
            "title": "get_by_title",
        }[by]
        code = f"page.{method}({target['value']!r}{exact})"
    if isinstance(target.get("nth"), int):
        code += f".nth({target['nth']})"
    return code


def step_lines(step: dict) -> list[str]:
    action = step["action"]
    comment = f"# {_one_line(describe_step(step))}"
    if action == "goto":
        return [comment, f"goto(page, state, {_py_value(step['url'])})"]
    if action == "set_viewport":
        return [comment, f"page.set_viewport_size({{'width': {int(step['width'])}, 'height': {int(step['height'])}}})"]
    if action == "throttle":
        return [
            comment,
            "cdp = context.new_cdp_session(page)",
            f"cdp.send('Network.emulateNetworkConditions', THROTTLE[{step['profile']!r}])",
        ]
    if action == "manual":
        return [comment, f"pytest.skip({('Manual step: ' + str(step['text']))!r})"]
    if action == "assert":
        return [comment] + _assert_lines(step)
    loc = _locator(step["target"])
    simple = {
        "click": "click()",
        "dblclick": "dblclick()",
        "clear": "clear()",
        "check": "check()",
        "uncheck": "uncheck()",
        "hover": "hover()",
    }
    if action in simple:
        return [comment, f"{loc}.{simple[action]}"]
    if action == "fill":
        return [comment, f"{loc}.fill({_py_value(step['value'])})"]
    if action == "select":
        return [comment, f"{loc}.select_option({_py_value(step['value'])})"]
    if action == "press":
        return [comment, f"{loc}.press({_py_value(step['value'])})"]
    if action == "wait_for":
        return [comment, f"{loc}.wait_for(state={step.get('state', 'visible')!r})"]
    raise ValueError(f"Unknown action {action}")


_CHECKS_REQUIRING_EXPECTED = {
    "status_equals",
    "status_in",
    "url_contains",
    "url_starts_with",
    "title_contains",
    "text_contains",
    "text_equals",
    "value_equals",
    "count_equals",
}


def _assert_lines(step: dict) -> list[str]:
    check = step["check"]
    expected = step.get("expected")
    if check in _CHECKS_REQUIRING_EXPECTED and expected is None:
        raise ValueError(f"The '{check}' check needs an 'expected' value.")
    if check == "status_equals":
        assert expected is not None
        return [f"assert status(state) == {int(expected)}, f'Expected status {int(expected)}, got {{status(state)}}'"]
    if check == "status_in":
        assert expected is not None
        return [f"assert status(state) in {list(expected)!r}"]
    if check == "is_https":
        return ["assert page.url.startswith('https://'), page.url"]
    if check == "url_contains":
        assert expected is not None
        return [f"expect(page).to_have_url(re.compile(re.escape({_py_value(expected)})))"]
    if check == "url_starts_with":
        assert expected is not None
        return [f"expect(page).to_have_url(re.compile('^' + re.escape({_py_value(expected)})))"]
    if check == "url_matches":
        return [f"expect(page).to_have_url(re.compile({expected!r}))"]
    if check == "title_contains":
        assert expected is not None
        return [f"expect(page).to_have_title(re.compile(re.escape({_py_value(expected)})))"]
    if check == "title_matches":
        return [f"expect(page).to_have_title(re.compile({expected!r}))"]
    if check == "no_console_errors":
        return [
            "errors = [c for c in state['console'] if c.startswith(('[error]', '[pageerror]'))]",
            "assert not errors, errors[:3]",
        ]
    if check == "no_horizontal_scroll":
        return [
            "widths = page.evaluate('() => [document.documentElement.scrollWidth, "
            "document.documentElement.clientWidth]')",
            "assert widths[0] <= widths[1] + 1, f'Page is {widths[0]} px wide on a {widths[1]} px screen'",
        ]
    if check == "load_time_under_ms":
        return [
            "# Load-time checks are measured by the Anvil engine; skipped in exported scripts "
            f"(limit {_one_line(expected)} ms)"
        ]
    loc = _locator(step["target"])
    mapping = {
        "visible": "to_be_visible()",
        "hidden": "to_be_hidden()",
        "enabled": "to_be_enabled()",
        "disabled": "to_be_disabled()",
    }
    if check in mapping:
        return [f"expect({loc}).{mapping[check]}"]
    if check == "text_contains":
        assert expected is not None
        return [f"expect({loc}).to_contain_text({_py_value(expected)})"]
    if check == "text_equals":
        assert expected is not None
        return [f"expect({loc}).to_have_text({_py_value(expected)})"]
    if check == "value_equals":
        assert expected is not None
        return [f"expect({loc}).to_have_value({_py_value(expected)})"]
    if check == "count_equals":
        assert expected is not None
        return [f"expect({loc}).to_have_count({int(expected)})"]
    raise ValueError(f"Unknown check {check}")


def function_name(case) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", f"{case.key} {case.title}".lower()).strip("_")
    return "test_" + slug[:70]


def case_function(case) -> str:
    lines = [
        f"def {function_name(case)}(session):",
        f'    """{_docstring_text(case.key)}: {_docstring_text(case.title)}',
        "",
        f"    Expected: {_docstring_text(case.expected_result)}",
        '    """',
        "    page, context, state = session",
    ]
    for step in case.steps:
        for line in step_lines(step):
            lines.append("    " + line)
    return "\n".join(lines)


def export_plan(plan, cases, filename: str = "test_anvil_export.py") -> str:
    header = HEADER.format(
        plan_title=_docstring_text(plan.title),
        exported=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        base_url=plan.target_url,
        base_url_doc=_docstring_text(plan.target_url),
        filename=filename,
        throttle=THROTTLE_PROFILES,
    )
    bodies = [case_function(case) for case in cases]
    if not bodies:
        bodies = ["def test_nothing_approved_yet():\n    pytest.skip('Approve cases in Forkable-Test-Anvil first')"]
    return header + "\n\n" + "\n\n\n".join(bodies) + "\n"
