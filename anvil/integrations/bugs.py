"""File a bug for a confirmed product failure, with evidence, without duplicates.

Rules:
* Only results a person has confirmed as "Product bug" can be filed.
* The title describes the failure, not the test.
* Each failure has a fingerprint. If an open bug with the same fingerprint label
  (Jira) or tag (Azure DevOps) exists, it is linked instead of creating a new one.
* The screenshot, Playwright trace and console log are attached.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from anvil.core.activity import log_activity
from anvil.execution.engine import describe_step
from anvil.execution.models import BugLink, CaseResult, Tracker
from anvil.integrations.http import IntegrationError
from anvil.integrations.textfmt import adf_document, html_sections

PRIORITY_NAMES = {"high": "High", "medium": "Medium", "low": "Low"}
ADO_PRIORITY = {"high": 1, "medium": 2, "low": 3}


@dataclass
class BugContent:
    title: str
    preconditions: str
    steps: list[str]
    expected: str
    actual: str
    environment: str
    fingerprint: str
    label: str
    attachments: list[Path]

    def sections(self) -> list[tuple[str, list[str] | str]]:
        return [
            ("Preconditions", self.preconditions or "None"),
            ("Steps to reproduce", self.steps),
            ("Expected result", self.expected),
            ("Actual result", self.actual),
            ("Environment", self.environment),
        ]


def failure_headline(result: CaseResult) -> str:
    case = result.case
    if result.failed_step is not None and result.failed_step < len(case.steps):
        step = case.steps[result.failed_step]
        sentence = describe_step(step)
        if sentence.startswith("Check "):
            sentence = "Expected: " + sentence[len("Check ") :]
        return f"{sentence} - failed ({case.key})"[:240]
    return f"{(result.message or case.title)[:200]} ({case.key})"


def build_content(result: CaseResult) -> BugContent:
    case = result.case
    run = result.run
    last = result.failed_step if result.failed_step is not None else len(case.steps) - 1
    steps = [describe_step(step) for step in case.steps[: last + 1]]
    media = Path(settings.MEDIA_ROOT)
    attachments = [media / rel for rel in (result.screenshot, result.trace) if rel and (media / rel).is_file()]
    console_path = None
    if result.screenshot:
        candidate = (media / result.screenshot).parent / "console.log"
        if candidate.is_file():
            console_path = candidate
    if console_path:
        attachments.append(console_path)
    label = f"anvil-fp-{result.fingerprint}"
    return BugContent(
        title=failure_headline(result),
        preconditions=case.preconditions,
        steps=steps,
        expected=case.expected_result,
        actual=result.message or "The check failed.",
        environment=(
            f"Base URL: {run.base_url}\nBrowser: Chromium{(' / ' + run.browser_channel) if run.browser_channel else ''}"
            f"\nRun: #{run.pk} on {run.created_at:%Y-%m-%d %H:%M} UTC\nTest case: {case.key} {case.title}"
            f"\nFingerprint: {result.fingerprint}"
        ),
        fingerprint=result.fingerprint,
        label=label,
        attachments=attachments,
    )


def file_bug(result: CaseResult, tracker: str, user) -> BugLink:
    if not result.can_file_bug:
        raise IntegrationError("Only failed results confirmed as 'Product bug' can be filed.")
    existing_link = result.bugs.filter(tracker=tracker).first()
    if existing_link:
        return existing_link
    content = build_content(result)
    workspace = result.run.workspace
    if tracker == Tracker.JIRA:
        link = _file_jira(workspace, result, content, user)
    elif tracker == Tracker.ADO:
        link = _file_ado(workspace, result, content, user)
    else:
        raise IntegrationError(f"Unknown tracker {tracker!r}")
    verb = "Linked existing" if link.reused_existing else "Filed"
    log_activity(workspace, user, "bug.filed", f"{verb} {link} for {result.case.key}", result)
    return link


def _file_jira(workspace, result: CaseResult, content: BugContent, user) -> BugLink:
    from anvil.integrations.jira import client_for_workspace

    cfg = workspace.config
    if not cfg.jira_project_key:
        raise IntegrationError("Set the Jira project key in Settings.")
    client = client_for_workspace(workspace)
    existing = client.find_open_by_label(cfg.jira_project_key, content.label)
    if existing:
        return BugLink.objects.create(
            result=result,
            tracker=Tracker.JIRA,
            external_id=existing.key,
            url=existing.url,
            fingerprint=content.fingerprint,
            reused_existing=True,
            created_by=user,
        )
    issue = client.create_issue(
        cfg.jira_project_key,
        cfg.jira_bug_issue_type or "Bug",
        content.title,
        adf_document(content.sections()),
        labels=["anvil", content.label],
        priority=PRIORITY_NAMES.get(result.case.priority),
    )
    attached = 0
    for path in content.attachments:
        client.add_attachment(issue.key, path)
        attached += 1
    return BugLink.objects.create(
        result=result,
        tracker=Tracker.JIRA,
        external_id=issue.key,
        url=issue.url,
        fingerprint=content.fingerprint,
        attachments=attached,
        created_by=user,
    )


def _file_ado(workspace, result: CaseResult, content: BugContent, user) -> BugLink:
    from anvil.integrations.ado import client_for_workspace

    client = client_for_workspace(workspace)
    existing = client.find_open_bug_by_tag(content.label)
    if existing:
        return BugLink.objects.create(
            result=result,
            tracker=Tracker.ADO,
            external_id=str(existing.id),
            url=existing.url,
            fingerprint=content.fingerprint,
            reused_existing=True,
            created_by=user,
        )
    item = client.create_work_item(
        "Bug",
        {
            "System.Title": content.title,
            "Microsoft.VSTS.TCM.ReproSteps": html_sections(content.sections()),
            "System.Tags": f"anvil; {content.label}",
            "Microsoft.VSTS.Common.Priority": ADO_PRIORITY.get(result.case.priority, 2),
        },
    )
    attached = 0
    for path in content.attachments:
        url = client.upload_attachment(path)
        client.link_attachment(item.id, url, comment=f"Evidence from run #{result.run_id}")
        attached += 1
    return BugLink.objects.create(
        result=result,
        tracker=Tracker.ADO,
        external_id=str(item.id),
        url=item.url,
        fingerprint=content.fingerprint,
        attachments=attached,
        created_by=user,
    )
