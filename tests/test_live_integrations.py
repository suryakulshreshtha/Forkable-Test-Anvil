"""Optional smoke tests against *real* Jira, Azure DevOps and AI provider accounts.

Every test here is skipped, with the reason printed, unless its own environment
variables are set. None of this runs in CI and none of it is run by default locally —
it exists for a person who wants to check their own real credentials actually work the
way Settings -> (Jira / Azure DevOps) Test connection, or Settings -> AI provider ->
Test connection, would, from the command line instead of the browser.

This never calls the demo/simulated server that test_integrations.py uses, and it
never reads credentials from a workspace or the database: each test builds a client
directly from the environment variables below, so nothing here needs a signed-in
session or stored, encrypted secrets.

docs/testing.md#-live-integration-smoke-tests lists every variable and what to set it
to. Nothing in this file asks for, stores, prints or has ever seen a real credential:
set them in your own shell, never commit them, and never set them in CI.
"""

from __future__ import annotations

import os

import pytest

from anvil.ai.providers import ProviderConfig, check_connection
from anvil.integrations.ado import AdoClient
from anvil.integrations.jira import JiraClient

pytestmark = pytest.mark.live


def _env(name: str) -> str:
    return os.environ.get(name, "")


def _missing(*names: str) -> list[str]:
    return [name for name in names if not _env(name)]


_JIRA_VARS = ("ANVIL_LIVE_JIRA_BASE_URL", "ANVIL_LIVE_JIRA_EMAIL", "ANVIL_LIVE_JIRA_TOKEN")
_ADO_VARS = ("ANVIL_LIVE_ADO_ORG_URL", "ANVIL_LIVE_ADO_PROJECT", "ANVIL_LIVE_ADO_PAT")
_AI_VARS = ("ANVIL_LIVE_AI_PROVIDER", "ANVIL_LIVE_AI_MODEL", "ANVIL_LIVE_AI_API_KEY")


@pytest.mark.skipif(
    _missing(*_JIRA_VARS),
    reason=f"Set {', '.join(_missing(*_JIRA_VARS))} to run this against a real Jira site.",
)
def test_live_jira_connection():
    client = JiraClient(_env("ANVIL_LIVE_JIRA_BASE_URL"), _env("ANVIL_LIVE_JIRA_EMAIL"), _env("ANVIL_LIVE_JIRA_TOKEN"))
    me = client.myself()
    assert me.get("accountId") or me.get("emailAddress"), f"Unexpected /myself reply: {me}"


@pytest.mark.skipif(
    _missing(*_ADO_VARS),
    reason=f"Set {', '.join(_missing(*_ADO_VARS))} to run this against a real Azure DevOps project.",
)
def test_live_ado_connection():
    client = AdoClient(_env("ANVIL_LIVE_ADO_ORG_URL"), _env("ANVIL_LIVE_ADO_PROJECT"), _env("ANVIL_LIVE_ADO_PAT"))
    project = client.check()
    assert project.get("name"), f"Unexpected project reply: {project}"


@pytest.mark.skipif(
    _missing(*_AI_VARS),
    reason=f"Set {', '.join(_missing(*_AI_VARS))} to run this against a real AI provider.",
)
def test_live_ai_provider_connection():
    config = ProviderConfig(
        provider=_env("ANVIL_LIVE_AI_PROVIDER"),
        model=_env("ANVIL_LIVE_AI_MODEL"),
        api_key=_env("ANVIL_LIVE_AI_API_KEY"),
        azure_endpoint=_env("ANVIL_LIVE_AI_AZURE_ENDPOINT"),
        azure_deployment=_env("ANVIL_LIVE_AI_AZURE_DEPLOYMENT"),
    )
    message = check_connection(config)
    assert message
