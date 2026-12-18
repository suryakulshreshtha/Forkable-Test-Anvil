"""End to end: generate a plan from the live demo shop, review it, run it through the
worker, check the stored results and evidence, then run the exported pytest file."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.urls import reverse

from anvil.core import queue
from anvil.execution.codegen import export_plan
from anvil.execution.models import CaseResult, Run, RunStatus
from anvil.planning.models import CaseStatus, PlanStatus, RequirementSource, TestDataItem, TestPlan

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def browser_settings(settings, channel, tmp_path):
    settings.ANVIL = {
        **settings.ANVIL,
        "BROWSER_CHANNEL": channel,
        "ASSERT_TIMEOUT_MS": 2500,
        "ACTION_TIMEOUT_MS": 3000,
    }
    settings.MEDIA_ROOT = str(tmp_path / "media")
    return settings


def test_generate_review_run_and_export(buggy_site, workspace, users, client_for, browser_settings, demo_cases):
    plan = TestPlan.objects.create(
        workspace=workspace,
        title="Demo shop",
        target_url=buggy_site,
        created_by=users["lead"],
        status=PlanStatus.GENERATING,
    )
    RequirementSource.objects.create(plan=plan, kind="manual", text="- Shoppers can sign in and see products")
    queue.enqueue("generate_plan", {"plan_id": plan.pk}, workspace)
    assert queue.work("test:1", burst=True) == 1

    plan.refresh_from_db()
    assert plan.status == PlanStatus.READY, plan.generation_error
    titles = set(plan.cases.values_list("title", flat=True))
    assert {
        "Sign in with valid credentials",
        "Sign in with a wrong password shows an error",
        "Unknown page returns HTTP 404",
    } <= titles

    # A lead approves the lint-clean drafts; the login case needs a person to add its check.
    lead = client_for("lead")
    lead.post(reverse("plan_approve_clean", args=[plan.pk]))
    login = plan.cases.get(title="Sign in with valid credentials")
    assert login.status == CaseStatus.NEEDS_CLARIFICATION
    fixed = next(c for c in demo_cases if c["key"] == "TC-006")
    login.steps = fixed["steps"]
    login.save()
    lead.post(reverse("case_set_status", args=[login.pk, "approved"]))
    for key, value, secret in (
        ("username", "demo_user", False),
        ("password", "demo-pass-123", True),
        ("wrong_password", "nope-nope", False),
    ):
        item = TestDataItem(plan=plan, key=key)
        item.set_value(value, secret)
        item.save()

    approved = plan.cases.filter(status=CaseStatus.APPROVED).count()
    assert approved >= 7
    response = client_for("engineer").post(reverse("run_plan", args=[plan.pk]))
    run = Run.objects.get(plan=plan)
    assert response.status_code == 302
    assert queue.work("test:1", burst=True) == 1

    run.refresh_from_db()
    assert run.status == RunStatus.FINISHED, run.error
    assert run.totals["total"] == approved
    results = {r.case.title: r for r in CaseResult.objects.filter(run=run).select_related("case")}
    assert results["Unknown page returns HTTP 404"].status == "failed"
    assert results["Home page loads without browser console errors"].status == "failed"
    assert results["Home page fits a 375 px wide phone screen"].status == "failed"
    assert results["Sign in with valid credentials"].status == "failed"
    assert results["Sign in with a wrong password shows an error"].status == "failed"
    assert results["Home page responds with HTTP 200 and has a title"].status == "passed"
    assert results["Home page still loads on a slow network"].status == "passed"

    failed = results["Unknown page returns HTTP 404"]
    assert failed.suggested_cause == "product_bug" and failed.fingerprint
    shot = client_for("viewer").get(reverse("evidence", args=[failed.screenshot.removeprefix("evidence/")]))
    assert shot.status_code == 200 and shot["Content-Type"] == "image/png"
    detail = client_for("viewer").get(failed.get_absolute_url())
    assert detail.status_code == 200 and b"Expected status 404" in detail.content

    # The exported file runs on its own with plain pytest, against the healthy and the buggy shop.
    code = export_plan(plan, plan.cases.filter(status=CaseStatus.APPROVED).order_by("key"))
    export = Path(browser_settings.MEDIA_ROOT) / "test_export_demo.py"
    export.write_text(code, encoding="utf-8")
    env = {
        **os.environ,
        "ANVIL_BROWSER_CHANNEL": browser_settings.ANVIL["BROWSER_CHANNEL"],
        "ANVIL_DATA_USERNAME": "demo_user",
        "ANVIL_DATA_PASSWORD": "demo-pass-123",
        "ANVIL_DATA_WRONG_PASSWORD": "nope-nope",
        "ANVIL_BASE_URL": buggy_site,
    }
    buggy = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:django", str(export)],
        env=env,
        capture_output=True,
        text=True,
        cwd=export.parent,
        timeout=300,
    )
    assert "5 failed" in buggy.stdout, buggy.stdout[-3000:]

    from demo_target.server import serve_in_thread

    server, healthy = serve_in_thread(0, bugs=False)
    try:
        env["ANVIL_BASE_URL"] = healthy
        ok = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:django", str(export)],
            env=env,
            capture_output=True,
            text=True,
            cwd=export.parent,
            timeout=300,
        )
    finally:
        server.shutdown()
    assert ok.returncode == 0, ok.stdout[-3000:]
