"""Run structured test cases in a real browser with Playwright.

This module has no database code on purpose: Playwright's sync API runs an event
loop in the calling thread, and Django refuses ORM calls from such a thread. The
worker therefore runs the engine in its own thread (see ``services.py``).

Design rules (each one fixes a real failure mode):

* Every check is a real assertion. ``status_equals`` reads the status of the last
  page load; it is never assumed.
* Elements are found by role, label, placeholder and so on, never by matching a
  sentence. Playwright's strict mode makes an ambiguous target fail loudly.
* There are no fixed sleeps. Actions and checks wait for conditions.
* A case with missing data is BLOCKED, not FAILED. A case with manual steps is
  BLOCKED with a clear reason.
* Each case gets a fresh browser context, so one case cannot leak state into another.
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin, urlparse

from anvil.ai.schema import PLACEHOLDER, THROTTLE_PROFILES, placeholders_in

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Playwright

SECRET_MASK = "••••"


# ----------------------------------------------------------------- data shapes
@dataclass
class CaseSpec:
    key: str
    title: str
    steps: list[dict]
    data: dict[str, str] = field(default_factory=dict)
    secret_keys: set[str] = field(default_factory=set)


@dataclass
class StepRecord:
    index: int
    action: str
    description: str
    status: str  # ok | failed | skipped
    duration_ms: int = 0
    detail: str = ""

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class CaseOutcome:
    key: str
    status: str  # passed | failed | blocked | error
    failure_kind: str = ""
    message: str = ""
    failed_step: int | None = None
    steps: list[StepRecord] = field(default_factory=list)
    duration_ms: int = 0
    console: list[str] = field(default_factory=list)
    screenshot: str = ""
    trace: str = ""
    video: str = ""


@dataclass
class EngineOptions:
    base_url: str
    evidence_dir: Path
    headless: bool = True
    channel: str = ""
    action_timeout_ms: int = 10_000
    assert_timeout_ms: int = 5_000
    navigation_timeout_ms: int = 30_000
    trace_on_failure: bool = True
    trace_with_secrets: bool = False
    video_on_failure: bool = False
    allowed_hosts: set[str] | None = None
    viewport: tuple[int, int] = (1280, 800)
    # Carry cookies and local storage from one case to the next (for example, stay
    # signed in). Each case still gets its own context, trace and video; only the
    # stored session state is handed on. Off by default: independent cases are the
    # safer default, because one case's state cannot then change another's result.
    keep_session: bool = False


class CheckFailed(AssertionError):
    """A check in the test did not hold. Treated as a possible product bug."""


class BlockedError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


# -------------------------------------------------------------- human wording
def describe_target(target: dict | None) -> str:
    if not target:
        return ""
    by = target.get("by")
    if by == "role":
        name = target.get("name")
        return f'{target.get("role")} "{name}"' if name else str(target.get("role"))
    labels = {
        "label": "field labelled",
        "placeholder": "field with placeholder",
        "text": "text",
        "alt": "image with alt text",
        "title": "element titled",
        "test_id": "test id",
        "css": "CSS",
    }
    return f'{labels.get(str(by), by)} "{target.get("value")}"'


def describe_step(step: dict) -> str:
    """Plain-English description of a step, used in reports and bug tickets."""
    action = step.get("action")
    target = describe_target(step.get("target"))
    value = step.get("value", "")
    if step.get("description"):
        return str(step["description"])
    if action == "goto":
        return f"Open {step.get('url')}"
    if action in {"click", "dblclick", "hover", "check", "uncheck", "clear"}:
        verb = {
            "click": "Click",
            "dblclick": "Double-click",
            "hover": "Hover over",
            "check": "Tick",
            "uncheck": "Untick",
            "clear": "Clear",
        }[action]
        return f"{verb} the {target}"
    if action == "fill":
        return f'Type "{value}" into the {target}'
    if action == "select":
        return f'Choose "{value}" in the {target}'
    if action == "press":
        return f"Press {value} in the {target}"
    if action == "wait_for":
        return f"Wait until the {target} is {step.get('state', 'visible')}"
    if action == "set_viewport":
        return f"Resize the window to {step.get('width')} x {step.get('height')}"
    if action == "throttle":
        return f"Set network speed to '{step.get('profile')}'"
    if action == "manual":
        return f"(Manual) {step.get('text')}"
    if action == "assert":
        check = step.get("check")
        expected = step.get("expected")
        phrases = {
            "status_equals": f"Check the page status is {expected}",
            "status_in": f"Check the page status is one of {expected}",
            "url_contains": f'Check the address contains "{expected}"',
            "url_matches": f"Check the address matches /{expected}/",
            "url_starts_with": f'Check the address starts with "{expected}"',
            "is_https": "Check the page is served over HTTPS",
            "title_contains": f'Check the title contains "{expected}"',
            "title_matches": f"Check the title matches /{expected}/",
            "visible": f"Check the {target} is visible",
            "hidden": f"Check the {target} is hidden",
            "enabled": f"Check the {target} is enabled",
            "disabled": f"Check the {target} is disabled",
            "text_contains": f'Check the {target} contains "{expected}"',
            "text_equals": f'Check the {target} reads exactly "{expected}"',
            "value_equals": f'Check the {target} has value "{expected}"',
            "count_equals": f"Check there are exactly {expected} of {target}",
            "no_console_errors": "Check the browser console has no errors",
            "no_horizontal_scroll": "Check the page does not scroll sideways",
            "load_time_under_ms": f"Check the page loaded in under {expected} ms",
        }
        return phrases.get(str(check), f"Check {check}")
    return str(action)


# ------------------------------------------------------------------ helpers
def resolve(value, data: dict[str, str], base_url: str):
    if not isinstance(value, str):
        return value

    def substitute(match: re.Match) -> str:
        name = match.group(1)
        if name == "base_url":
            return base_url
        return data[name[5:]]

    return PLACEHOLDER.sub(substitute, value)


def mask(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, SECRET_MASK)
    return text


def absolute_url(base_url: str, url: str) -> str:
    if re.match(r"^https?://", url, re.I):
        return url
    return urljoin(base_url.rstrip("/") + "/", url.lstrip("/"))


def build_locator(page, target: dict):
    by = target["by"]
    exact = target.get("exact", False)
    if by == "role":
        kwargs = {"exact": exact}
        if target.get("name"):
            kwargs["name"] = target["name"]
        locator = page.get_by_role(target["role"], **kwargs)
    elif by == "label":
        locator = page.get_by_label(target["value"], exact=exact)
    elif by == "placeholder":
        locator = page.get_by_placeholder(target["value"], exact=exact)
    elif by == "text":
        locator = page.get_by_text(target["value"], exact=exact)
    elif by == "alt":
        locator = page.get_by_alt_text(target["value"], exact=exact)
    elif by == "title":
        locator = page.get_by_title(target["value"], exact=exact)
    elif by == "test_id":
        locator = page.get_by_test_id(target["value"])
    elif by == "css":
        locator = page.locator(target["value"])
    else:  # pragma: no cover - schema validation prevents this
        raise ValueError(f"Unknown target type {by}")
    if isinstance(target.get("nth"), int):
        locator = locator.nth(target["nth"])
    return locator


# ------------------------------------------------------------------- engine
class Engine:
    """Owns one Playwright browser. Use as a context manager in a single thread."""

    def __init__(self, options: EngineOptions):
        self.options = options
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._session_state: Any = None

    def __enter__(self) -> Engine:
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        if self.options.channel:
            self._browser = self._playwright.chromium.launch(
                headless=self.options.headless, channel=self.options.channel
            )
        else:
            self._browser = self._playwright.chromium.launch(headless=self.options.headless)
        return self

    def __exit__(self, *exc) -> None:
        try:
            if self._browser:
                self._browser.close()
        finally:
            if self._playwright:
                self._playwright.stop()

    # ------------------------------------------------------------ probing
    def probe(self, url: str) -> dict:
        """Open *url* and return its status, title, final URL and accessibility snapshot."""
        self._check_host(url)
        assert self._browser is not None, "probe() must be called inside a 'with Engine(...)' block"
        context = self._browser.new_context(viewport={"width": 1280, "height": 800})
        try:
            page = context.new_page()
            page.set_default_timeout(self.options.navigation_timeout_ms)
            response = None
            try:
                response = page.goto(url, wait_until="load")
            except Exception as exc:  # report, do not crash generation
                return {"url": url, "status": None, "title": "", "snapshot": "", "error": str(exc)}
            snapshot = page.locator("body").aria_snapshot()
            return {
                "url": page.url,
                "status": response.status if response else None,
                "title": page.title(),
                "snapshot": snapshot,
                "error": "",
            }
        finally:
            context.close()

    def _check_host(self, url: str) -> None:
        allowed = self.options.allowed_hosts
        if allowed is None:
            return
        host = (urlparse(url).hostname or "").lower()
        if host and host not in allowed:
            raise BlockedError(
                "policy",
                f"{host} is not an allowed target host. Add it in Settings > Allowed target hosts.",
            )

    # --------------------------------------------------------------- running
    def run_case(self, spec: CaseSpec) -> CaseOutcome:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import expect

        started = time.monotonic()
        outcome = CaseOutcome(key=spec.key, status="passed")
        secrets = [spec.data.get(k, "") for k in spec.secret_keys]

        missing = sorted(k for k in placeholders_in(spec.steps) if not spec.data.get(k))
        if missing:
            outcome.status, outcome.failure_kind = "blocked", "data"
            outcome.message = "Missing test data: " + ", ".join(missing) + ". Add it on the plan page."
            return outcome
        manual = [i for i, s in enumerate(spec.steps) if s.get("action") == "manual"]
        if manual:
            outcome.status, outcome.failure_kind = "blocked", "manual"
            outcome.message = "This case has manual steps. Record its result from the manual runner."
            outcome.failed_step = manual[0]
            return outcome

        case_dir = self.options.evidence_dir / f"{spec.key}-{uuid.uuid4().hex[:6]}"
        case_dir.mkdir(parents=True, exist_ok=True)
        assert self._browser is not None, "run_case() must be called inside a 'with Engine(...)' block"
        context = self._browser.new_context(
            viewport={"width": self.options.viewport[0], "height": self.options.viewport[1]},
            record_video_dir=str(case_dir / "video") if self.options.video_on_failure else None,
            storage_state=self._session_state if self.options.keep_session else None,
        )
        tracing = self.options.trace_on_failure and (self.options.trace_with_secrets or not spec.secret_keys)
        if tracing:
            context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page()
        page.set_default_timeout(self.options.action_timeout_ms)
        page.set_default_navigation_timeout(self.options.navigation_timeout_ms)
        expect.set_options(timeout=self.options.assert_timeout_ms)

        state = {"last_response": None, "load_ms": None}
        console: list[str] = []
        page.on("console", lambda msg: console.append(f"[{msg.type}] {msg.text}"))
        page.on("pageerror", lambda err: console.append(f"[pageerror] {err}"))

        def on_response(response):
            try:
                if response.request.is_navigation_request() and response.frame == page.main_frame:
                    state["last_response"] = response
            except PlaywrightError:
                pass

        page.on("response", on_response)

        for index, raw_step in enumerate(spec.steps):
            step = {k: resolve(v, spec.data, self.options.base_url) for k, v in raw_step.items()}
            description = mask(describe_step(raw_step), secrets)
            step_started = time.monotonic()
            try:
                self._run_step(page, context, step, state, console, expect)
            except CheckFailed as exc:
                self._fail(outcome, index, "failed", "assertion", str(exc), secrets)
            except AssertionError as exc:  # raised by Playwright's expect()
                self._fail(
                    outcome,
                    index,
                    "failed",
                    "assertion",
                    f"{describe_step(raw_step)} - {_short_expect_message(str(exc))}",
                    secrets,
                )
            except BlockedError as exc:
                self._fail(outcome, index, "blocked", exc.kind, str(exc), secrets)
            except PlaywrightTimeout as exc:
                kind = "navigation" if raw_step.get("action") == "goto" else "locator"
                self._fail(
                    outcome,
                    index,
                    "error" if kind == "navigation" else "failed",
                    kind,
                    _locator_message(raw_step, exc),
                    secrets,
                )
            except PlaywrightError as exc:
                text = str(exc)
                if "strict mode violation" in text:
                    self._fail(
                        outcome,
                        index,
                        "failed",
                        "locator",
                        f"More than one element matches the {describe_target(raw_step.get('target'))}. "
                        "Make the target more specific.",
                        secrets,
                    )
                elif "net::" in text or raw_step.get("action") == "goto":
                    self._fail(outcome, index, "error", "navigation", text.splitlines()[0], secrets)
                else:
                    self._fail(outcome, index, "error", "engine", text.splitlines()[0], secrets)
            except Exception as exc:  # pragma: no cover - last-resort safety net
                self._fail(outcome, index, "error", "engine", f"{type(exc).__name__}: {exc}", secrets)

            elapsed = int((time.monotonic() - step_started) * 1000)
            if outcome.status == "passed":
                outcome.steps.append(StepRecord(index, raw_step.get("action", ""), description, "ok", elapsed))
                continue
            outcome.steps.append(
                StepRecord(index, raw_step.get("action", ""), description, "failed", elapsed, outcome.message)
            )
            for later, rest in enumerate(spec.steps[index + 1 :], start=index + 1):
                outcome.steps.append(
                    StepRecord(later, rest.get("action", ""), mask(describe_step(rest), secrets), "skipped")
                )
            break

        failed = outcome.status != "passed"
        if failed:
            try:
                shot = case_dir / "failure.png"
                page.screenshot(path=str(shot), full_page=True)
                outcome.screenshot = str(shot)
            except PlaywrightError:
                pass
        if tracing:
            if failed:
                trace = case_dir / "trace.zip"
                context.tracing.stop(path=str(trace))
                outcome.trace = str(trace)
            else:
                context.tracing.stop()
        video = page.video
        if self.options.keep_session:
            try:
                self._session_state = context.storage_state()
            except PlaywrightError:
                pass
        context.close()
        if video is not None:
            try:
                video_path = Path(video.path())
                if failed:
                    outcome.video = str(video_path)
                else:
                    video_path.unlink(missing_ok=True)
            except PlaywrightError:
                pass
        outcome.console = [mask(line, secrets) for line in console][:500]
        if failed:
            (case_dir / "console.log").write_text("\n".join(outcome.console), encoding="utf-8")
        elif not any(case_dir.iterdir()):
            case_dir.rmdir()
        outcome.duration_ms = int((time.monotonic() - started) * 1000)
        return outcome

    @staticmethod
    def _fail(outcome: CaseOutcome, index: int, status: str, kind: str, message: str, secrets: list[str]) -> None:
        outcome.status = status
        outcome.failure_kind = kind
        outcome.failed_step = index
        outcome.message = mask(message, secrets)[:2000]

    # -------------------------------------------------------------- one step
    def _run_step(self, page, context, step: dict, state: dict, console: list[str], expect) -> None:
        from playwright.sync_api import Error as PlaywrightError

        action = step["action"]
        if action == "goto":
            url = absolute_url(self.options.base_url, step["url"])
            self._check_host(url)
            state["last_response"] = None
            started = time.monotonic()
            try:
                response = page.goto(url, wait_until="load")
                if response is not None:
                    state["last_response"] = response
            except PlaywrightError as exc:
                # Chromium turns some empty 4xx/5xx pages into an error. The response
                # event has still recorded the real status, so use it.
                if "ERR_HTTP_RESPONSE_CODE_FAILURE" not in str(exc) or state["last_response"] is None:
                    raise
            state["load_ms"] = int((time.monotonic() - started) * 1000)
            return
        if action == "set_viewport":
            page.set_viewport_size({"width": int(step["width"]), "height": int(step["height"])})
            return
        if action == "throttle":
            if context.browser is None or context.browser.browser_type.name != "chromium":
                raise BlockedError("policy", "Network throttling needs a Chromium-based browser.")
            session = context.new_cdp_session(page)
            session.send("Network.enable")
            session.send("Network.emulateNetworkConditions", THROTTLE_PROFILES[step["profile"]])
            return
        if action == "assert":
            self._check(page, step, state, console, expect)
            return

        locator = build_locator(page, step["target"])
        if action == "click":
            locator.click()
        elif action == "dblclick":
            locator.dblclick()
        elif action == "fill":
            locator.fill(str(step["value"]))
        elif action == "clear":
            locator.clear()
        elif action == "select":
            locator.select_option(str(step["value"]))
        elif action == "check":
            locator.check()
        elif action == "uncheck":
            locator.uncheck()
        elif action == "press":
            locator.press(str(step["value"]))
        elif action == "hover":
            locator.hover()
        elif action == "wait_for":
            locator.wait_for(state=step.get("state", "visible"))
        else:  # pragma: no cover - schema validation prevents this
            raise ValueError(f"Unknown action {action}")

    def _check(self, page, step: dict, state: dict, console: list[str], expect) -> None:
        check = step["check"]
        expected = step.get("expected")

        if check in {"status_equals", "status_in"}:
            response = state["last_response"]
            if response is None:
                raise CheckFailed("No page load was recorded before this status check.")
            actual = response.status
            if expected is None:
                raise CheckFailed(f"The '{check}' check needs an 'expected' value.")
            wanted = [expected] if check == "status_equals" else list(expected)
            if actual not in wanted:
                raise CheckFailed(f"Expected status {_join(wanted)} for {response.url}, got {actual}.")
            return
        if check == "is_https":
            if not page.url.lower().startswith("https://"):
                raise CheckFailed(f"Expected an https:// address, got {page.url}")
            return
        if check == "url_contains":
            expect(page).to_have_url(re.compile(re.escape(str(expected))))
            return
        if check == "url_starts_with":
            expect(page).to_have_url(re.compile("^" + re.escape(str(expected))))
            return
        if check == "url_matches":
            expect(page).to_have_url(re.compile(str(expected)))
            return
        if check == "title_contains":
            expect(page).to_have_title(re.compile(re.escape(str(expected))))
            return
        if check == "title_matches":
            expect(page).to_have_title(re.compile(str(expected)))
            return
        if check == "no_console_errors":
            errors = [line for line in console if line.startswith(("[error]", "[pageerror]"))]
            if errors:
                raise CheckFailed(f"{len(errors)} console error(s), first: {errors[0][:300]}")
            return
        if check == "no_horizontal_scroll":
            widths = page.evaluate(
                "() => ({scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth})"
            )
            if widths["scroll"] > widths["client"] + 1:
                raise CheckFailed(
                    f"The page is {widths['scroll']} px wide on a {widths['client']} px screen, so it scrolls sideways."
                )
            return
        if check == "load_time_under_ms":
            if state["load_ms"] is None:
                raise CheckFailed("No page load was recorded before this timing check.")
            if expected is None:
                raise CheckFailed("The 'load_time_under_ms' check needs an 'expected' value.")
            if state["load_ms"] >= int(expected):
                raise CheckFailed(f"The page took {state['load_ms']} ms to load; the limit is {expected} ms.")
            return

        locator = build_locator(page, step["target"])
        if check == "visible":
            expect(locator).to_be_visible()
        elif check == "hidden":
            expect(locator).to_be_hidden()
        elif check == "enabled":
            expect(locator).to_be_enabled()
        elif check == "disabled":
            expect(locator).to_be_disabled()
        elif check == "text_contains":
            expect(locator).to_contain_text(str(expected))
        elif check == "text_equals":
            expect(locator).to_have_text(str(expected))
        elif check == "value_equals":
            expect(locator).to_have_value(str(expected))
        elif check == "count_equals":
            if expected is None:
                raise CheckFailed("The 'count_equals' check needs an 'expected' value.")
            expect(locator).to_have_count(int(expected))
        else:  # pragma: no cover
            raise ValueError(f"Unknown check {check}")


def _join(values: list) -> str:
    return " or ".join(str(v) for v in values)


def _short_expect_message(text: str) -> str:
    """Turn Playwright's multi-line assertion error into one readable sentence."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if "element(s) not found" in text:
        return "no matching element was found on the page."
    actual = next((line.split(":", 1)[1].strip() for line in lines if line.startswith("Actual value:")), "")
    for marker in ("Call log", "- "):
        lines = [line for line in lines if not line.startswith(marker)]
    first = lines[0] if lines else "a check did not hold"
    for prefix, words in (
        ("Locator expected", "the element was expected"),
        ("Page title expected", "the page title was expected"),
        ("Page URL expected", "the page address was expected"),
    ):
        if first.startswith(prefix):
            first = words + first[len(prefix) :]
    if actual:
        return f"{first[0].lower()}{first[1:]}, but the actual value was {actual}."[:600]
    return first[:600]


def _locator_message(step: dict, exc: Exception) -> str:
    target = describe_target(step.get("target"))
    if target:
        return f"Could not find the {target} within the time limit. The page may have changed or the target is wrong."
    return str(exc).splitlines()[0]
