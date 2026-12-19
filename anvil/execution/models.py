"""Test runs, per-case results with evidence, and links to filed bugs."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.urls import reverse

from anvil.core.models import Workspace
from anvil.planning.models import TestCase, TestPlan


class RunStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    FINISHED = "finished", "Finished"
    FAILED = "failed", "Could not run"


class Run(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="runs")
    plan = models.ForeignKey(TestPlan, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=10, choices=RunStatus.choices, default=RunStatus.QUEUED)
    base_url = models.URLField()
    headless = models.BooleanField(default=True)
    keep_session = models.BooleanField(
        default=False, help_text="Cookies and local storage carry over from one case to the next."
    )
    case_keys = models.JSONField(
        default=list, blank=True, help_text="Run only these approved cases; empty means all approved cases."
    )
    browser_channel = models.CharField(max_length=20, blank=True)
    totals = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    job = models.ForeignKey("core.Job", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Run #{self.pk} of {self.plan}"

    def get_absolute_url(self) -> str:
        return reverse("run_detail", args=[self.pk])

    @property
    def duration_seconds(self) -> float | None:
        if self.started_at and self.finished_at:
            return (self.finished_at - self.started_at).total_seconds()
        return None


class ResultStatus(models.TextChoices):
    PASSED = "passed", "Passed"
    FAILED = "failed", "Failed"
    BLOCKED = "blocked", "Blocked"
    ERROR = "error", "Error"
    SKIPPED = "skipped", "Skipped"


class FailureKind(models.TextChoices):
    NONE = "", "—"
    ASSERTION = "assertion", "A check did not hold"
    LOCATOR = "locator", "Element not found or ambiguous"
    NAVIGATION = "navigation", "Page could not be loaded"
    DATA = "data", "Missing test data"
    MANUAL = "manual", "Has manual steps"
    POLICY = "policy", "Blocked by safety rule"
    ENGINE = "engine", "Unexpected engine error"


class Cause(models.TextChoices):
    UNKNOWN = "", "Not reviewed"
    PRODUCT_BUG = "product_bug", "Product bug"
    TEST_ISSUE = "test_issue", "Test needs updating"
    ENVIRONMENT = "environment", "Environment problem"
    MISSING_DATA = "missing_data", "Missing test data"
    NOT_A_BUG = "not_a_bug", "Not a bug"


# A failure that a person confirmed as one of these says nothing about the product, so
# it is left out of pass rates instead of counting as a product failure. Failures that
# nobody has reviewed yet still count, because they may well be real bugs.
NOT_PRODUCT_CAUSES = frozenset({Cause.TEST_ISSUE, Cause.ENVIRONMENT, Cause.MISSING_DATA, Cause.NOT_A_BUG})


def is_test_problem(status: str, confirmed_cause: str) -> bool:
    """A failed result that a person confirmed was not caused by the product."""
    return status == ResultStatus.FAILED and confirmed_cause in NOT_PRODUCT_CAUSES


def pass_rate(results) -> int | None:
    """Percent of decided results that passed, from ``(status, confirmed_cause)`` pairs.

    Blocked, error and skipped results are not decided, and neither are failures that a
    person confirmed were test, data or environment problems.
    """
    passed = failed = 0
    for status, cause in results:
        if status == ResultStatus.PASSED:
            passed += 1
        elif status == ResultStatus.FAILED and not is_test_problem(status, cause):
            failed += 1
    return round(100 * passed / (passed + failed)) if passed + failed else None


SUGGESTED_CAUSE = {
    FailureKind.ASSERTION: Cause.PRODUCT_BUG,
    FailureKind.LOCATOR: Cause.TEST_ISSUE,
    FailureKind.NAVIGATION: Cause.ENVIRONMENT,
    FailureKind.DATA: Cause.MISSING_DATA,
}


class CaseResult(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="results")
    case = models.ForeignKey(TestCase, on_delete=models.CASCADE, related_name="results")
    status = models.CharField(max_length=10, choices=ResultStatus.choices)
    failure_kind = models.CharField(max_length=12, choices=FailureKind.choices, blank=True, default="")
    suggested_cause = models.CharField(max_length=15, choices=Cause.choices, blank=True, default="")
    confirmed_cause = models.CharField(max_length=15, choices=Cause.choices, blank=True, default="")
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    message = models.TextField(blank=True)
    failed_step = models.IntegerField(null=True, blank=True)
    step_log = models.JSONField(default=list, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    console_log = models.TextField(blank=True)
    screenshot = models.CharField(max_length=300, blank=True)
    trace = models.CharField(max_length=300, blank=True)
    video = models.CharField(max_length=300, blank=True)
    fingerprint = models.CharField(max_length=16, blank=True, db_index=True)
    manual = models.BooleanField(default=False, help_text="Recorded by a person, not the engine")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["run_id", "case__key"]

    def __str__(self) -> str:
        return f"{self.case.key} {self.get_status_display()} (run {self.run_id})"

    def get_absolute_url(self) -> str:
        return reverse("result_detail", args=[self.pk])

    @property
    def cause(self) -> str:
        return self.confirmed_cause or self.suggested_cause

    @property
    def can_file_bug(self) -> bool:
        return self.status == ResultStatus.FAILED and self.confirmed_cause == Cause.PRODUCT_BUG


class Tracker(models.TextChoices):
    JIRA = "jira", "Jira"
    ADO = "ado", "Azure DevOps"


class BugLink(models.Model):
    result = models.ForeignKey(CaseResult, on_delete=models.CASCADE, related_name="bugs")
    tracker = models.CharField(max_length=10, choices=Tracker.choices)
    external_id = models.CharField(max_length=40)
    url = models.URLField(max_length=500)
    fingerprint = models.CharField(max_length=16)
    reused_existing = models.BooleanField(default=False, help_text="An open bug with the same fingerprint was found")
    attachments = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.get_tracker_display()} {self.external_id}"
