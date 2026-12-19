"""Jira and Azure DevOps clients against a fake HTTP session (no network)."""

from pathlib import Path

import pytest

from anvil.execution.models import CaseResult, Run
from anvil.integrations import ado as ado_module
from anvil.integrations import bugs
from anvil.integrations import jira as jira_module
from anvil.integrations.http import IntegrationError
from anvil.planning.models import TestCase, TestPlan


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.text = text or str(self._payload)
        self.headers = {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.headers = {}
        self.auth = None

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.replies.pop(0)


def test_jira_search_uses_the_new_jql_endpoint():
    client = jira_module.JiraClient("https://team.atlassian.net/jira/boards", "qa@example.com", "token")
    client.session = FakeSession(
        [
            Resp(
                payload={
                    "issues": [
                        {
                            "key": "KAN-1",
                            "fields": {
                                "summary": "Login",
                                "description": {
                                    "type": "doc",
                                    "content": [
                                        {"type": "paragraph", "content": [{"type": "text", "text": "As a user"}]}
                                    ],
                                },
                            },
                        }
                    ],
                    "isLast": True,
                }
            )
        ]
    )
    issues = client.search("project = KAN")
    method, url, kwargs = client.session.calls[0]
    assert (method, url) == ("POST", "https://team.atlassian.net/rest/api/3/search/jql")
    assert kwargs["json"]["jql"] == "project = KAN"
    assert issues[0].key == "KAN-1" and "As a user" in issues[0].as_requirement_text()


def test_jira_attachment_sends_the_no_check_header(tmp_path):
    client = jira_module.JiraClient("https://team.atlassian.net", "qa@example.com", "token")
    client.session = FakeSession([Resp(payload=[])])
    shot = tmp_path / "failure.png"
    shot.write_bytes(b"png")
    client.add_attachment("KAN-2", shot)
    method, url, kwargs = client.session.calls[0]
    assert url.endswith("/rest/api/3/issue/KAN-2/attachments")
    assert kwargs["headers"]["X-Atlassian-Token"] == "no-check"


def test_http_errors_are_explained():
    client = jira_module.JiraClient("https://team.atlassian.net", "qa@example.com", "token")
    client.session = FakeSession([Resp(status=401, text="Unauthorized")])
    with pytest.raises(IntegrationError, match="rejected"):
        client.myself()


def test_ado_bug_is_created_with_json_patch():
    client = ado_module.AdoClient("https://dev.azure.com/acme/", "Web Shop", "pat")
    client.session = FakeSession([Resp(payload={"id": 77, "fields": {"System.Title": "t"}})])
    item = client.create_work_item("Bug", {"System.Title": "t"})
    method, url, kwargs = client.session.calls[0]
    assert url == "https://dev.azure.com/acme/Web%20Shop/_apis/wit/workitems/$Bug"
    assert kwargs["headers"]["Content-Type"] == "application/json-patch+json"
    assert kwargs["params"]["api-version"] == "7.1"
    assert kwargs["json"] == [{"op": "add", "path": "/fields/System.Title", "value": "t"}]
    assert item.url.endswith("/_workitems/edit/77")


@pytest.fixture
def failed_result(workspace, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    plan = TestPlan.objects.create(workspace=workspace, title="Shop", target_url="http://shop.test")
    case = TestCase.objects.create(
        plan=plan,
        workspace=workspace,
        key="TC-006",
        title="Sign in shows products",
        priority="high",
        expected_result="Products heading visible",
        steps=[
            {"action": "goto", "url": "/login"},
            {"action": "assert", "check": "visible", "target": {"by": "role", "role": "heading", "name": "Products"}},
        ],
    )
    run = Run.objects.create(workspace=workspace, plan=plan, base_url=plan.target_url)
    evidence = Path(tmp_path) / "evidence" / f"run-{run.pk}" / "TC-006-x"
    evidence.mkdir(parents=True)
    (evidence / "failure.png").write_bytes(b"png")
    (evidence / "console.log").write_text("[error] boom")
    return CaseResult.objects.create(
        run=run,
        case=case,
        status="failed",
        failure_kind="assertion",
        message="heading not found",
        failed_step=1,
        fingerprint="abc123def456",
        screenshot=f"evidence/run-{run.pk}/TC-006-x/failure.png",
    )


def test_unconfirmed_failures_cannot_be_filed(failed_result):
    with pytest.raises(IntegrationError, match="Product bug"):
        bugs.file_bug(failed_result, "jira", None)


def test_bug_title_describes_the_failure_not_the_test(failed_result):
    content = bugs.build_content(failed_result)
    assert content.title.startswith('Expected: the heading "Products" is visible')
    assert "TC-006" in content.title
    assert [p.name for p in content.attachments] == ["failure.png", "console.log"]
    assert content.label == "anvil-fp-abc123def456"


def test_open_duplicate_is_linked_instead_of_filing_again(failed_result, monkeypatch):
    failed_result.confirmed_cause = "product_bug"
    failed_result.save()
    workspace = failed_result.run.workspace
    workspace.config.jira_project_key = "KAN"
    workspace.config.save()

    class FakeJira:
        created = []

        def find_open_by_label(self, project, label):
            assert label == "anvil-fp-abc123def456"
            return jira_module.JiraIssue(key="KAN-41", summary="", description="", url="https://t/browse/KAN-41")

        def create_issue(self, *a, **k):
            self.created.append(a)

    monkeypatch.setattr(jira_module, "client_for_workspace", lambda ws: FakeJira())
    link = bugs.file_bug(failed_result, "jira", None)
    assert link.reused_existing and link.external_id == "KAN-41" and FakeJira.created == []


def test_new_bug_gets_evidence_attached(failed_result, monkeypatch):
    failed_result.confirmed_cause = "product_bug"
    failed_result.save()
    attached = []

    class FakeAdo:
        def find_open_bug_by_tag(self, tag):
            return None

        def create_work_item(self, kind, fields):
            assert kind == "Bug" and "anvil-fp-abc123def456" in fields["System.Tags"]
            assert fields["Microsoft.VSTS.Common.Priority"] == 1
            return ado_module.WorkItem(5, fields["System.Title"], "Bug", "New", "", "", "https://x/5")

        def upload_attachment(self, path):
            return f"https://x/att/{path.name}"

        def link_attachment(self, item_id, url, comment=""):
            attached.append(url)

    monkeypatch.setattr(ado_module, "client_for_workspace", lambda ws: FakeAdo())
    link = bugs.file_bug(failed_result, "ado", None)
    assert link.external_id == "5" and link.attachments == 2 and len(attached) == 2


class FakeJira:
    def __init__(self, issues, children=()):
        self.issues = {i.key: i for i in issues}
        self.children = list(children)
        self.searches = []

    def get_issue(self, key):
        return self.issues[key]

    def search(self, jql, limit=50):
        self.searches.append(jql)
        return self.children


def test_an_epic_brings_its_child_stories(monkeypatch):
    from anvil.planning.ingest import fetch_jira_requirements

    epic = jira_module.JiraIssue("KAN-5", "Checkout", "Epic text", issue_type="Epic")
    story = jira_module.JiraIssue("KAN-6", "Pay by card", "As a shopper I pay by card", issue_type="Story")
    fake = FakeJira([epic], children=[story])
    monkeypatch.setattr(jira_module, "client_for_workspace", lambda workspace: fake)
    refs = [ref for ref, _, _ in fetch_jira_requirements(None, "https://x.atlassian.net/browse/KAN-5")]
    assert refs == ["KAN-5", "KAN-6"] and fake.searches == ["parent = KAN-5 ORDER BY key"]


def test_a_story_does_not_search_for_children(monkeypatch):
    from anvil.planning.ingest import fetch_jira_requirements

    fake = FakeJira([jira_module.JiraIssue("KAN-6", "Pay", "text", issue_type="Story")])
    monkeypatch.setattr(jira_module, "client_for_workspace", lambda workspace: fake)
    assert [r for r, _, _ in fetch_jira_requirements(None, "KAN-6")] == ["KAN-6"] and fake.searches == []


def test_a_saved_filter_link_runs_the_filter(monkeypatch):
    from anvil.planning.ingest import fetch_jira_requirements

    fake = FakeJira([], children=[jira_module.JiraIssue("KAN-9", "Search", "text")])
    monkeypatch.setattr(jira_module, "client_for_workspace", lambda workspace: fake)
    refs = fetch_jira_requirements(None, "https://x.atlassian.net/issues/?filter=10001")
    assert [r for r, _, _ in refs] == ["KAN-9"] and fake.searches == ["filter = 10001"]
