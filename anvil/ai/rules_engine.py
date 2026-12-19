"""A deterministic test generator that needs no AI and no internet.

It reads the live page's accessibility snapshot and the requirement text and
produces a baseline set of cases: page health, error handling, console errors,
responsive layout, slow network, HTTPS, and sign-in checks when a sign-in form is
found. Anything it cannot know for sure is marked "needs clarification" instead
of being guessed. Each acceptance criterion in the requirements becomes a draft
case so nothing is silently dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

_ARIA_LINE = re.compile(r'^\s*-\s+(?P<role>[a-z]+)(?:\s+"(?P<name>(?:[^"\\]|\\.)*)")?')
_ARIA_URL = re.compile(r"^\s*-\s+/url:\s*(?P<url>\S+)")
_AC_LINE = re.compile(
    r"^\s*(?:[-*•]|\d+[.)]|AC\s*\d*[:.)-]|Given\b|When\b|Then\b|Scenario\b|Acceptance criteria:)\s*(?P<text>.+)$",
    re.I,
)
_LOGIN_WORDS = re.compile(r"\b(sign|log)\s*-?\s*in\b|\blogin\b", re.I)
_USER_WORDS = re.compile(r"user\s*name|username|e-?mail|login\s*id|user id", re.I)
_PASSWORD_WORDS = re.compile(r"pass\s*word|passcode|pin\b", re.I)


@dataclass
class AriaNode:
    role: str
    name: str
    url: str = ""


@dataclass
class PageInfo:
    url: str
    status: int | None = None
    title: str = ""
    nodes: list[AriaNode] = field(default_factory=list)

    def find(self, role: str, pattern: re.Pattern | None = None) -> AriaNode | None:
        for node in self.nodes:
            if node.role == role and (pattern is None or pattern.search(node.name)):
                return node
        return None

    def has_role(self, role: str) -> bool:
        return any(node.role == role for node in self.nodes)


def parse_aria_snapshot(snapshot: str) -> list[AriaNode]:
    nodes: list[AriaNode] = []
    for line in snapshot.splitlines():
        url_match = _ARIA_URL.match(line)
        if url_match and nodes:
            nodes[-1].url = url_match.group("url")
            continue
        match = _ARIA_LINE.match(line)
        if match:
            name = (match.group("name") or "").replace('\\"', '"')
            nodes.append(AriaNode(role=match.group("role"), name=name))
    return nodes


def acceptance_criteria(text: str) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        match = _AC_LINE.match(line)
        if match:
            sentence = match.group("text").strip().rstrip(".")
            if len(sentence) >= 12 and sentence not in found:
                found.append(sentence)
    return found[:25]


def _case(title, category, test_type, priority, steps, expected, *, data=None, refs=None, clarify="", preconditions=""):
    return {
        "title": title,
        "category": category,
        "test_type": test_type,
        "priority": priority,
        "preconditions": preconditions,
        "requirement_refs": refs or [],
        "data_requirements": data or [],
        "steps": steps,
        "expected_result": expected,
        "needs_clarification": bool(clarify),
        "clarification_question": clarify,
    }


def _path(url: str, base_url: str) -> str:
    parsed = urlparse(url)
    base = urlparse(base_url)
    if parsed.netloc and parsed.netloc != base.netloc:
        return url
    return parsed.path or "/"


def generate(base_url: str, pages: list[PageInfo], requirements: str = "") -> dict:
    """Return ``{"plan": {...}, "cases": [...]}`` in the same shape the AI produces."""
    home = pages[0] if pages else PageInfo(url=base_url)
    home_path = _path(home.url, base_url)
    is_https = base_url.lower().startswith("https://")
    cases: list[dict] = []

    cases.append(
        _case(
            "Home page responds with HTTP 200 and has a title",
            "Smoke",
            "positive",
            "high",
            [
                {"action": "goto", "url": home_path},
                {"action": "assert", "check": "status_equals", "expected": 200},
                {"action": "assert", "check": "title_matches", "expected": r"\S"},
            ],
            "The page loads with status 200 and the browser tab shows a title.",
        )
    )

    cases.append(
        _case(
            "Unknown page returns HTTP 404",
            "Error handling",
            "negative",
            "medium",
            [
                {"action": "goto", "url": "/anvil-check-missing-page"},
                {"action": "assert", "check": "status_equals", "expected": 404},
            ],
            "A page that does not exist answers with status 404, not 200.",
        )
    )

    cases.append(
        _case(
            "Home page loads without browser console errors",
            "Quality",
            "positive",
            "medium",
            [
                {"action": "goto", "url": home_path},
                {"action": "assert", "check": "no_console_errors"},
            ],
            "No errors are written to the browser console while the page loads.",
        )
    )

    responsive_steps = [
        {"action": "set_viewport", "width": 375, "height": 667},
        {"action": "goto", "url": home_path},
    ]
    if home.has_role("main"):
        responsive_steps.append({"action": "assert", "check": "visible", "target": {"by": "role", "role": "main"}})
    responsive_steps.append({"action": "assert", "check": "no_horizontal_scroll"})
    cases.append(
        _case(
            "Home page fits a 375 px wide phone screen",
            "Responsive",
            "positive",
            "medium",
            responsive_steps,
            "The page shows its main content and does not scroll sideways on a 375 x 667 screen.",
        )
    )

    cases.append(
        _case(
            "Home page still loads on a slow network",
            "Performance",
            "positive",
            "low",
            [
                {"action": "throttle", "profile": "slow"},
                {"action": "goto", "url": home_path},
                {"action": "assert", "check": "status_equals", "expected": 200},
                {"action": "assert", "check": "title_matches", "expected": r"\S"},
                {"action": "throttle", "profile": "none"},
            ],
            "With 400 ms latency and about 50 KB/s bandwidth the page still loads and shows its title.",
        )
    )

    if is_https:
        cases.append(
            _case(
                "Site is served over HTTPS",
                "Security",
                "positive",
                "high",
                [
                    {"action": "goto", "url": home_path},
                    {"action": "assert", "check": "is_https"},
                ],
                "The address bar shows an https:// address.",
            )
        )
        http_url = "http://" + base_url.split("://", 1)[1].rstrip("/") + home_path
        cases.append(
            _case(
                "HTTP address redirects to HTTPS",
                "Security",
                "positive",
                "high",
                [
                    {"action": "goto", "url": http_url},
                    {"action": "assert", "check": "url_starts_with", "expected": "https://"},
                ],
                "Opening the http:// address ends on the https:// address. "
                "This is a positive test: the redirect is the expected behaviour.",
            )
        )

    login_page = next((p for p in pages if p.find("textbox", _PASSWORD_WORDS) or p.find("textbox", _USER_WORDS)), None)
    if login_page:
        user_box = login_page.find("textbox", _USER_WORDS)
        password_box = login_page.find("textbox", _PASSWORD_WORDS)
        submit = login_page.find("button", _LOGIN_WORDS) or login_page.find("button")
        if user_box and password_box and submit:
            login_path = _path(login_page.url, base_url)
            fill_steps: list[dict[str, object]] = [
                {"action": "goto", "url": login_path},
                {"action": "fill", "target": {"by": "label", "value": user_box.name}, "value": "{{data.username}}"},
                {"action": "fill", "target": {"by": "label", "value": password_box.name}, "value": "{{data.password}}"},
                {"action": "click", "target": {"by": "role", "role": "button", "name": submit.name}},
            ]
            data = [
                {"key": "username", "secret": False, "description": "A valid test account user name"},
                {"key": "password", "secret": True, "description": "Password for that account"},
            ]
            cases.append(
                _case(
                    "Sign in with valid credentials",
                    "Authentication",
                    "positive",
                    "high",
                    fill_steps,
                    "The user is signed in and sees the signed-in page.",
                    data=data,
                    clarify=(
                        "What should a signed-in user see? Add a check, for example a heading that is visible "
                        "or a URL the browser should land on, then approve."
                    ),
                    preconditions="A test account exists.",
                )
            )
            wrong = [dict(step) for step in fill_steps]
            wrong[2] = {
                "action": "fill",
                "target": {"by": "label", "value": password_box.name},
                "value": "{{data.wrong_password}}",
            }
            wrong.append({"action": "assert", "check": "visible", "target": {"by": "role", "role": "alert"}})
            wrong.append({"action": "assert", "check": "url_contains", "expected": login_path})
            cases.append(
                _case(
                    "Sign in with a wrong password shows an error",
                    "Authentication",
                    "negative",
                    "high",
                    wrong,
                    "The user stays on the sign-in page and an error alert is shown.",
                    data=[
                        data[0],
                        {
                            "key": "wrong_password",
                            "secret": False,
                            "description": "Any password that is not the real one",
                        },
                    ],
                    preconditions="A test account exists.",
                )
            )

    for criterion in acceptance_criteria(requirements):
        cases.append(
            _case(
                criterion[:200],
                "Requirement",
                "positive",
                "medium",
                [{"action": "manual", "text": criterion}],
                criterion,
                refs=[criterion[:120]],
                clarify="Turn this requirement into browser steps and checks, or keep it as a manual case.",
            )
        )

    title = home.title or urlparse(base_url).netloc
    plan = {
        "title": f"Baseline tests for {title}",
        "objective": "Check that the application is reachable, behaves correctly on errors, works on small "
        "screens and slow networks, and that every stated requirement has a test.",
        "scope": f"Pages under {base_url} that were reachable when the plan was generated.",
        "out_of_scope": "Load testing, penetration testing and anything behind sign-in that needs data not provided.",
        "approach": "Automated browser checks with Playwright for anything a script can verify. Requirements that "
        "need human judgement start as manual cases.",
        "risks": "Cases marked 'needs clarification' cannot run until a person adds the missing checks.",
    }
    return {"plan": plan, "cases": cases}
