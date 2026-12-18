"""Jira Cloud REST API v3 client (email + API token).

Search uses ``POST /rest/api/3/search/jql``; Atlassian removed the older
``/rest/api/3/search`` endpoint.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import requests

from anvil.core.urlnorm import normalize_jira_base_url
from anvil.integrations.http import IntegrationError, request
from anvil.integrations.textfmt import adf_to_text

FIELDS = ["summary", "description", "issuetype", "status", "labels", "priority"]


@dataclass
class JiraIssue:
    key: str
    summary: str
    description: str
    issue_type: str = ""
    status: str = ""
    labels: list[str] = field(default_factory=list)
    url: str = ""

    def as_requirement_text(self) -> str:
        return f"{self.key} ({self.issue_type}): {self.summary}\n\n{self.description}".strip()


class JiraClient:
    service = "Jira"

    def __init__(self, base_url: str, email: str, api_token: str):
        if not (base_url and email and api_token):
            raise IntegrationError("Jira is not set up. Add the site URL, email and API token in Settings.")
        self.base_url = normalize_jira_base_url(base_url)
        self.session = requests.Session()
        self.session.auth = (email, api_token)
        self.session.headers.update({"Accept": "application/json"})

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _call(self, method: str, path: str, **kwargs):
        return request(self.session, method, self._url(path), service=self.service, **kwargs)

    # ------------------------------------------------------------- reads
    def myself(self) -> dict:
        return self._call("GET", "/rest/api/3/myself").json()

    def _issue_from(self, raw: dict) -> JiraIssue:
        fields = raw.get("fields", {})
        return JiraIssue(
            key=raw["key"],
            summary=fields.get("summary") or "",
            description=adf_to_text(fields.get("description")).strip(),
            issue_type=(fields.get("issuetype") or {}).get("name", ""),
            status=(fields.get("status") or {}).get("name", ""),
            labels=fields.get("labels") or [],
            url=f"{self.base_url}/browse/{raw['key']}",
        )

    def get_issue(self, key: str) -> JiraIssue:
        raw = self._call("GET", f"/rest/api/3/issue/{key}", params={"fields": ",".join(FIELDS)}).json()
        return self._issue_from(raw)

    def search(self, jql: str, limit: int = 50) -> list[JiraIssue]:
        issues: list[JiraIssue] = []
        token = None
        while len(issues) < limit:
            body = {"jql": jql, "fields": FIELDS, "maxResults": min(50, limit - len(issues))}
            if token:
                body["nextPageToken"] = token
            data = self._call("POST", "/rest/api/3/search/jql", json=body).json()
            issues += [self._issue_from(raw) for raw in data.get("issues", [])]
            token = data.get("nextPageToken")
            if not token or data.get("isLast"):
                break
        return issues

    def _agile_issues(self, path: str, limit: int = 50) -> list[JiraIssue]:
        data = self._call("GET", path, params={"maxResults": limit, "fields": ",".join(FIELDS)}).json()
        return [self._issue_from(raw) for raw in data.get("issues", [])]

    def board_issues(self, board_id: int) -> list[JiraIssue]:
        return self._agile_issues(f"/rest/agile/1.0/board/{board_id}/issue")

    def sprint_issues(self, sprint_id: int) -> list[JiraIssue]:
        return self._agile_issues(f"/rest/agile/1.0/sprint/{sprint_id}/issue")

    # ------------------------------------------------------------ writes
    def create_issue(
        self,
        project_key: str,
        issue_type: str,
        summary: str,
        description_adf: dict,
        labels: list[str],
        priority: str | None = None,
    ) -> JiraIssue:
        fields = {
            "project": {"key": project_key},
            "issuetype": {"name": issue_type},
            "summary": summary[:250],
            "description": description_adf,
            "labels": labels,
        }
        if priority:
            fields["priority"] = {"name": priority}
        try:
            data = self._call("POST", "/rest/api/3/issue", json={"fields": fields}).json()
        except IntegrationError as exc:
            if priority and exc.status == 400 and "priority" in str(exc).lower():
                fields.pop("priority")
                data = self._call("POST", "/rest/api/3/issue", json={"fields": fields}).json()
            else:
                raise
        return JiraIssue(
            key=data["key"],
            summary=summary,
            description="",
            issue_type=issue_type,
            url=f"{self.base_url}/browse/{data['key']}",
        )

    def add_attachment(self, key: str, path: Path) -> None:
        with path.open("rb") as handle:
            self._call(
                "POST",
                f"/rest/api/3/issue/{key}/attachments",
                headers={"X-Atlassian-Token": "no-check"},
                files={"file": (path.name, handle)},
            )

    def find_open_by_label(self, project_key: str, label: str) -> JiraIssue | None:
        jql = f'project = "{project_key}" AND labels = "{label}" AND statusCategory != Done ORDER BY created DESC'
        found = self.search(jql, limit=1)
        return found[0] if found else None


def client_for_workspace(workspace) -> JiraClient:
    from anvil.core.models import Secret, SecretName

    cfg = workspace.config
    return JiraClient(cfg.jira_base_url, cfg.jira_email, Secret.get_value(workspace, SecretName.JIRA_API_TOKEN))
