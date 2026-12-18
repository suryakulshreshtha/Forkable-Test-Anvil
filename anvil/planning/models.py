"""Test plans, their requirement sources, test cases and test data."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.urls import reverse

from anvil.core import vault
from anvil.core.models import Workspace


class PlanStatus(models.TextChoices):
    GENERATING = "generating", "Generating"
    READY = "ready", "Ready"
    FAILED = "failed", "Generation failed"


class TestPlan(models.Model):
    __test__ = False  # tell pytest this is not a test class

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="plans")
    title = models.CharField(max_length=200)
    target_url = models.URLField(help_text="Base address of the app under test, e.g. https://staging.example.com")
    instructions = models.TextField(blank=True, help_text="Anything the generator should focus on or avoid")
    ground_on_live_page = models.BooleanField(
        default=True, help_text="Open the target page first so locators match real elements"
    )
    objective = models.TextField(blank=True)
    scope = models.TextField(blank=True)
    out_of_scope = models.TextField(blank=True)
    approach = models.TextField(blank=True)
    risks = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=PlanStatus.choices, default=PlanStatus.GENERATING)
    generator_label = models.CharField(max_length=120, blank=True)
    generation_error = models.TextField(blank=True)
    job = models.ForeignKey("core.Job", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("plan_detail", args=[self.pk])

    def data_values(self) -> tuple[dict[str, str], set[str]]:
        """All test data for this plan, decrypted, plus the set of secret keys."""
        values: dict[str, str] = {}
        secret_keys: set[str] = set()
        for item in self.data_items.all():
            values[item.key] = item.value
            if item.is_secret:
                secret_keys.add(item.key)
        return values, secret_keys


class SourceKind(models.TextChoices):
    MANUAL = "manual", "Typed or pasted text"
    FILE = "file", "Uploaded file"
    JIRA = "jira", "Jira"
    ADO = "ado", "Azure DevOps"


class RequirementSource(models.Model):
    plan = models.ForeignKey(TestPlan, on_delete=models.CASCADE, related_name="sources")
    kind = models.CharField(max_length=10, choices=SourceKind.choices)
    reference = models.CharField(max_length=500, blank=True, help_text="File name, issue key, work item ID or query")
    title = models.CharField(max_length=300, blank=True)
    text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.get_kind_display()}: {self.reference or self.title}"


class CaseStatus(models.TextChoices):
    DRAFT = "draft", "Draft (needs review)"
    NEEDS_CLARIFICATION = "needs_clarification", "Needs clarification"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class TestType(models.TextChoices):
    __test__ = False  # tell pytest this is not a test class

    POSITIVE = "positive", "Positive"
    NEGATIVE = "negative", "Negative"


class Priority(models.TextChoices):
    HIGH = "high", "High"
    MEDIUM = "medium", "Medium"
    LOW = "low", "Low"


class TestCase(models.Model):
    __test__ = False  # tell pytest this is not a test class

    plan = models.ForeignKey(TestPlan, on_delete=models.CASCADE, related_name="cases")
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="cases")
    key = models.CharField(max_length=20)
    title = models.CharField(max_length=300)
    category = models.CharField(max_length=60, default="Functional")
    test_type = models.CharField(max_length=10, choices=TestType.choices, default=TestType.POSITIVE)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    preconditions = models.TextField(blank=True)
    requirement_refs = models.JSONField(default=list, blank=True)
    data_requirements = models.JSONField(default=list, blank=True)
    steps = models.JSONField(default=list, blank=True)
    expected_result = models.TextField(blank=True)
    status = models.CharField(max_length=24, choices=CaseStatus.choices, default=CaseStatus.DRAFT)
    clarification_question = models.TextField(blank=True)
    lint = models.JSONField(default=list, blank=True)
    origin = models.CharField(max_length=20, default="manual")
    external_refs = models.JSONField(default=dict, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["plan_id", "key"]
        constraints = [models.UniqueConstraint(fields=["plan", "key"], name="unique_case_key_per_plan")]

    def __str__(self) -> str:
        return f"{self.key} {self.title}"

    def get_absolute_url(self) -> str:
        return reverse("case_edit", args=[self.pk])

    @property
    def lint_errors(self) -> list[dict]:
        return [issue for issue in self.lint if issue.get("severity") == "error"]

    @property
    def lint_warnings(self) -> list[dict]:
        return [issue for issue in self.lint if issue.get("severity") == "warning"]

    @property
    def is_runnable(self) -> bool:
        return self.status == CaseStatus.APPROVED and not self.lint_errors


class TestDataItem(models.Model):
    """A value a test needs, such as a username. Secret values are encrypted."""

    __test__ = False  # tell pytest this is not a test class

    plan = models.ForeignKey(TestPlan, on_delete=models.CASCADE, related_name="data_items")
    key = models.SlugField(max_length=60)
    plain_value = models.TextField(blank=True)
    secret_token = models.TextField(blank=True)
    is_secret = models.BooleanField(default=False)

    class Meta:
        ordering = ["key"]
        constraints = [models.UniqueConstraint(fields=["plan", "key"], name="unique_data_key_per_plan")]

    @property
    def value(self) -> str:
        return vault.decrypt(self.secret_token) if self.is_secret and self.secret_token else self.plain_value

    def set_value(self, value: str, secret: bool) -> None:
        self.is_secret = secret
        if secret:
            self.secret_token = vault.encrypt(value)
            self.plain_value = ""
        else:
            self.plain_value = value
            self.secret_token = ""

    @property
    def display_value(self) -> str:
        return vault.MASK if self.is_secret else self.plain_value

    def __str__(self) -> str:
        return f"{self.key}={self.display_value}"
