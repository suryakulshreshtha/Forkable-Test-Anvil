"""Push approved test cases to Jira or Azure DevOps.

* Azure DevOps: each case becomes a "Test Case" work item with real test steps,
  and is added to a test plan/suite if their IDs are set in Settings.
* Jira: Jira has no built-in test case type, so cases are created with the issue
  type chosen in Settings (default "Task"; create a "Test Case" type for clarity)
  and labelled ``anvil-test-case``. Xray and Zephyr are not supported yet.

A case that was already pushed is skipped, so pushing twice never duplicates.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field

from anvil.core.activity import log_activity
from anvil.execution.engine import describe_step
from anvil.integrations.textfmt import adf_document, ado_steps_xml
from anvil.planning.models import CaseStatus, TestPlan


@dataclass
class PushReport:
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _steps_pairs(case) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for step in case.steps:
        text = describe_step(step)
        if step.get("action") == "assert" and pairs:
            action, expected = pairs[-1]
            pairs[-1] = (action, f"{expected}\n{text}".strip())
        elif step.get("action") == "assert":
            pairs.append(("Observe the page", text))
        else:
            pairs.append((text, ""))
    return pairs


def push_to_ado(plan: TestPlan, user) -> PushReport:
    from anvil.integrations.ado import client_for_workspace

    report = PushReport()
    client = client_for_workspace(plan.workspace)
    cfg = plan.workspace.config
    created_ids: list[int] = []
    for case in plan.cases.filter(status=CaseStatus.APPROVED):
        if case.external_refs.get("ado"):
            report.skipped.append(case.key)
            continue
        item = client.create_work_item(
            "Test Case",
            {
                "System.Title": f"{case.key} {case.title}",
                "Microsoft.VSTS.TCM.Steps": ado_steps_xml(_steps_pairs(case)),
                "System.Description": (
                    f"<p>{html.escape(case.preconditions)}</p>"
                    f"<p><b>Expected:</b> {html.escape(case.expected_result)}</p>"
                ),
                "System.Tags": f"anvil; anvil-plan-{plan.pk}",
            },
        )
        case.external_refs = {**case.external_refs, "ado": {"id": item.id, "url": item.url}}
        case.save(update_fields=["external_refs", "updated_at"])
        created_ids.append(item.id)
        report.created.append(case.key)
    if created_ids and cfg.ado_test_plan_id and cfg.ado_test_suite_id:
        client.add_cases_to_suite(cfg.ado_test_plan_id, cfg.ado_test_suite_id, created_ids)
    log_activity(
        plan.workspace,
        user,
        "cases.pushed",
        f"Pushed {len(report.created)} cases of '{plan.title}' to Azure DevOps",
        plan,
    )
    return report


def push_to_jira(plan: TestPlan, user) -> PushReport:
    from anvil.integrations.jira import client_for_workspace

    report = PushReport()
    cfg = plan.workspace.config
    if not cfg.jira_project_key:
        from anvil.integrations.http import IntegrationError

        raise IntegrationError("Set the Jira project key in Settings.")
    client = client_for_workspace(plan.workspace)
    for case in plan.cases.filter(status=CaseStatus.APPROVED):
        if case.external_refs.get("jira"):
            report.skipped.append(case.key)
            continue
        description = adf_document(
            [
                ("Preconditions", case.preconditions or "None"),
                ("Steps", [describe_step(step) for step in case.steps]),
                ("Expected result", case.expected_result),
                ("Covers", ", ".join(case.requirement_refs) or "Not linked"),
            ]
        )
        issue = client.create_issue(
            cfg.jira_project_key,
            cfg.jira_testcase_issue_type or "Task",
            f"{case.key} {case.title}",
            description,
            labels=["anvil-test-case", f"anvil-plan-{plan.pk}"],
        )
        case.external_refs = {**case.external_refs, "jira": {"key": issue.key, "url": issue.url}}
        case.save(update_fields=["external_refs", "updated_at"])
        report.created.append(case.key)
    log_activity(
        plan.workspace, user, "cases.pushed", f"Pushed {len(report.created)} cases of '{plan.title}' to Jira", plan
    )
    return report
