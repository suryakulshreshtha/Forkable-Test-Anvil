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
