"""Shared test fixtures.

Browser tests (marked ``browser``) need a Chromium: either Playwright's own
(``python -m playwright install chromium``) or an installed Chrome selected with
``ANVIL_BROWSER_CHANNEL=chrome``. They are skipped automatically if neither works.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from anvil.core.models import Membership, Role, Workspace, WorkspaceSettings

FIXTURES = Path(__file__).parent / "fixtures"


@lru_cache(maxsize=1)
def browser_problem() -> str:
    """Empty string if a browser can be launched, else the reason it cannot."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            kwargs = {"headless": True}
            if os.environ.get("ANVIL_BROWSER_CHANNEL"):
                kwargs["channel"] = os.environ["ANVIL_BROWSER_CHANNEL"]
            p.chromium.launch(**kwargs).close()
        return ""
    except Exception as exc:  # pragma: no cover - depends on the machine
        return str(exc).splitlines()[0]


def gha_escape(value: str, *, is_property: bool = False) -> str:
    """Escape text for a GitHub Actions workflow command (``::error ...::message``)."""
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if is_property:
        value = value.replace(":", "%3A").replace(",", "%2C")
    return value


def pytest_terminal_summary(terminalreporter):
    """On GitHub Actions, turn every failing test into an error annotation.

    Annotations appear on the run's summary page and, unlike the raw job log, can be
    read through GitHub's public API without signing in, so a failure that only
    happens on one OS or Python version is visible from the run itself.
    """
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    root = terminalreporter.config.rootpath
    for report in terminalreporter.stats.get("failed", []) + terminalreporter.stats.get("error", []):
        path, line, _ = report.location
        crash = getattr(report.longrepr, "reprcrash", None)
        if crash is not None and crash.lineno and Path(crash.path).resolve() == (root / path).resolve():
            line = crash.lineno - 1  # point at the failing assert, not the def line
        title = f"{report.nodeid} ({report.when})"
        details = report.longreprtext[-4000:]
        terminalreporter.write_line(
            f"::error file={gha_escape(path.replace(os.sep, '/'), is_property=True)},"
            f"line={(line or 0) + 1},title={gha_escape(title, is_property=True)}::{gha_escape(details)}"
        )


def pytest_collection_modifyitems(config, items):
    if not any("browser" in item.keywords for item in items):
        return
    problem = browser_problem()
    if problem:
        skip = pytest.mark.skip(reason=f"No browser available: {problem}")
        for item in items:
            if "browser" in item.keywords:
                item.add_marker(skip)


@pytest.fixture
def workspace(db) -> Workspace:
    ws = Workspace.objects.create(name="QA Team", slug="qa-team")
    WorkspaceSettings.objects.create(workspace=ws)
    return ws


def _user(workspace, username: str, role: str):
    user = get_user_model().objects.create_user(username=username, password="pass-1234567")
    Membership.objects.create(user=user, workspace=workspace, role=role)
    return user


@pytest.fixture
def users(workspace) -> dict:
    return {role: _user(workspace, role, role) for role in (Role.VIEWER, Role.ENGINEER, Role.LEAD, Role.ADMIN)}


@pytest.fixture
def client_for(users):
    def make(role: str) -> Client:
        client = Client()
        client.force_login(users[role])
        return client

    return make


@pytest.fixture
def demo_cases() -> list[dict]:
    return json.loads((FIXTURES / "demo_cases.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def demo_site():
    from demo_target.server import serve_in_thread

    server, url = serve_in_thread(0, bugs=False)
    yield url
    server.shutdown()


@pytest.fixture(scope="module")
def buggy_site():
    from demo_target.server import serve_in_thread

    server, url = serve_in_thread(0, bugs=True)
    yield url
    server.shutdown()


@pytest.fixture
def channel() -> str:
    return os.environ.get("ANVIL_BROWSER_CHANNEL", "")
