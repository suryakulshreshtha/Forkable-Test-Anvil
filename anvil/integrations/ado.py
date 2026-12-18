"""Azure DevOps Services REST API client (personal access token, api-version 7.1)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import requests

from anvil.core.urlnorm import normalize_ado_org_url
from anvil.integrations.http import IntegrationError, request
from anvil.integrations.textfmt import html_to_text

API = "7.1"
CLOSED_STATES = ("Closed", "Done", "Removed", "Resolved")


@dataclass
class WorkItem:
    id: int
    title: str
    type: str
    state: str
    description: str
    acceptance: str
    url: str

    def as_requirement_text(self) -> str:
        text = f"#{self.id} ({self.type}): {self.title}\n\n{self.description}"
        if self.acceptance:
            text += f"\n\nAcceptance criteria:\n{self.acceptance}"
        return text.strip()


class AdoClient:
    service = "Azure DevOps"

    def __init__(self, org_url: str, project: str, pat: str):
        if not (org_url and project and pat):
            raise IntegrationError("Azure DevOps is not set up. Add the organization URL, project and PAT in Settings.")
        self.org_url = normalize_ado_org_url(org_url)
        self.project = project
        self.session = requests.Session()
        self.session.auth = ("", pat)
        self.session.headers.update({"Accept": "application/json"})

    @property
    def project_url(self) -> str:
        return f"{self.org_url}/{quote(self.project)}"

    def _call(self, method: str, url: str, **kwargs):
        params = kwargs.pop("params", {})
        params.setdefault("api-version", API)
        return request(self.session, method, url, service=self.service, params=params, **kwargs)

    # ------------------------------------------------------------- reads
    def check(self) -> dict:
        return self._call("GET", f"{self.org_url}/_apis/projects/{quote(self.project)}").json()

    def _item_from(self, raw: dict) -> WorkItem:
        fields = raw.get("fields", {})
        item_id = raw["id"]
        return WorkItem(
            id=item_id,
            title=fields.get("System.Title", ""),
            type=fields.get("System.WorkItemType", ""),
            state=fields.get("System.State", ""),
            description=html_to_text(fields.get("System.Description", "")),
            acceptance=html_to_text(fields.get("Microsoft.VSTS.Common.AcceptanceCriteria", "")),
            url=f"{self.project_url}/_workitems/edit/{item_id}",
        )

    def get_work_item(self, item_id: int) -> WorkItem:
        raw = self._call("GET", f"{self.project_url}/_apis/wit/workitems/{item_id}").json()
        return self._item_from(raw)

    def get_work_items(self, ids: list[int]) -> list[WorkItem]:
        items: list[WorkItem] = []
        for start in range(0, len(ids), 200):
            chunk = ids[start : start + 200]
            data = self._call(
                "GET", f"{self.project_url}/_apis/wit/workitems", params={"ids": ",".join(map(str, chunk))}
            ).json()
            items += [self._item_from(raw) for raw in data.get("value", [])]
        return items

    def run_wiql(self, wiql: str, limit: int = 50) -> list[WorkItem]:
        data = self._call(
            "POST", f"{self.project_url}/_apis/wit/wiql", json={"query": wiql}, params={"$top": limit}
        ).json()
        ids = [row["id"] for row in data.get("workItems", [])][:limit]
        return self.get_work_items(ids) if ids else []

    def run_saved_query(self, query_id: str, limit: int = 50) -> list[WorkItem]:
        data = self._call("GET", f"{self.project_url}/_apis/wit/wiql/{query_id}").json()
        ids = [row["id"] for row in data.get("workItems", [])][:limit]
        return self.get_work_items(ids) if ids else []

    # ------------------------------------------------------------ writes
    def create_work_item(self, work_item_type: str, fields: dict[str, object]) -> WorkItem:
        ops = [{"op": "add", "path": f"/fields/{name}", "value": value} for name, value in fields.items()]
        raw = self._call(
            "POST",
            f"{self.project_url}/_apis/wit/workitems/${quote(work_item_type)}",
            json=ops,
            headers={"Content-Type": "application/json-patch+json"},
        ).json()
        return self._item_from(raw)

    def upload_attachment(self, path: Path) -> str:
        data = self._call(
            "POST",
            f"{self.project_url}/_apis/wit/attachments",
            params={"fileName": path.name},
            data=path.read_bytes(),
            headers={"Content-Type": "application/octet-stream"},
        ).json()
        return data["url"]

    def link_attachment(self, item_id: int, attachment_url: str, comment: str = "") -> None:
        ops = [
            {
                "op": "add",
                "path": "/relations/-",
                "value": {"rel": "AttachedFile", "url": attachment_url, "attributes": {"comment": comment}},
            }
        ]
        self._call(
            "PATCH",
            f"{self.project_url}/_apis/wit/workitems/{item_id}",
            json=ops,
            headers={"Content-Type": "application/json-patch+json"},
        )

    def find_open_bug_by_tag(self, tag: str) -> WorkItem | None:
        states = ", ".join(f"'{s}'" for s in CLOSED_STATES)
        # The tag is our own hex fingerprint, never user input.
        wiql = (
            "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project "  # noqa: S608
            f"AND [System.WorkItemType] = 'Bug' AND [System.Tags] CONTAINS '{tag}' "
            f"AND [System.State] NOT IN ({states}) ORDER BY [System.CreatedDate] DESC"
        )
        found = self.run_wiql(wiql, limit=1)
        return found[0] if found else None

    def add_cases_to_suite(self, plan_id: int, suite_id: int, case_ids: list[int]) -> None:
        self._call(
            "POST",
            f"{self.project_url}/_apis/testplan/Plans/{plan_id}/Suites/{suite_id}/TestCase",
            json=[{"workItem": {"id": case_id}} for case_id in case_ids],
        )


def client_for_workspace(workspace) -> AdoClient:
    from anvil.core.models import Secret, SecretName

    cfg = workspace.config
    return AdoClient(cfg.ado_org_url, cfg.ado_project, Secret.get_value(workspace, SecretName.ADO_PAT))
