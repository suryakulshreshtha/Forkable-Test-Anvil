"""Workspaces, roles, settings, secrets, activity log and the background job queue."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from anvil.core import vault


class Role(models.TextChoices):
    VIEWER = "viewer", "Viewer"
    ENGINEER = "engineer", "QA engineer"
    LEAD = "lead", "QA lead"
    ADMIN = "admin", "Workspace admin"


ROLE_RANK = {Role.VIEWER: 0, Role.ENGINEER: 1, Role.LEAD: 2, Role.ADMIN: 3}


class Workspace(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=60, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Membership(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ENGINEER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "workspace"], name="unique_membership"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.workspace} ({self.get_role_display()})"


class AIProvider(models.TextChoices):
    RULES = "rules", "Built-in rules (no AI, works offline)"
    OPENAI = "openai", "OpenAI"
    ANTHROPIC = "anthropic", "Anthropic"
    # Also the "Copilot" choice from the earlier prototype: GitHub Models, the API that name
    # pointed to, was retired by GitHub on 30 July 2026, and GitHub sends people to Microsoft
    # Foundry, where Azure OpenAI deployments live. See docs/ai-providers.md.
    AZURE_OPENAI = "azure_openai", "Azure OpenAI (Microsoft Foundry)"
    GROQ = "groq", "Groq (approved models only)"


class EmbeddingProvider(models.TextChoices):
    HASHING = "hashing", "Local keyword hashing (offline)"
    OPENAI = "openai", "OpenAI embeddings"


class WorkspaceSettings(models.Model):
    workspace = models.OneToOneField(Workspace, on_delete=models.CASCADE, related_name="config")

    # AI
    ai_provider = models.CharField(max_length=20, choices=AIProvider.choices, default=AIProvider.RULES)
    ai_model = models.CharField(max_length=120, blank=True, help_text="Model ID, e.g. gpt-4.1 or claude-sonnet-4-5")
    azure_endpoint = models.URLField(blank=True, help_text="https://<resource>.openai.azure.com")
    azure_deployment = models.CharField(max_length=120, blank=True)
    azure_api_version = models.CharField(max_length=40, blank=True, default="2024-10-21")
    embedding_provider = models.CharField(
        max_length=20, choices=EmbeddingProvider.choices, default=EmbeddingProvider.HASHING
    )

    # Jira Cloud
    jira_base_url = models.URLField(blank=True)
    jira_email = models.EmailField(blank=True)
    jira_project_key = models.CharField(max_length=20, blank=True)
    jira_bug_issue_type = models.CharField(max_length=60, default="Bug")
    jira_testcase_issue_type = models.CharField(
        max_length=60, default="Task", help_text="Issue type used when pushing test cases"
    )

    # Azure DevOps
    ado_org_url = models.URLField(blank=True)
    ado_project = models.CharField(max_length=120, blank=True)
    ado_test_plan_id = models.PositiveIntegerField(null=True, blank=True)
    ado_test_suite_id = models.PositiveIntegerField(null=True, blank=True)

    # Execution safety
    allowed_target_hosts = models.TextField(
        blank=True,
        help_text="One host per line. Runs may only open these hosts (plus the plan's own host).",
    )

    updated_at = models.DateTimeField(auto_now=True)

    def allowed_hosts(self) -> set[str]:
        return {line.strip().lower() for line in self.allowed_target_hosts.splitlines() if line.strip()}

    def __str__(self) -> str:
        return f"Settings for {self.workspace}"


class SecretName(models.TextChoices):
    OPENAI_API_KEY = "openai_api_key", "OpenAI API key"
    ANTHROPIC_API_KEY = "anthropic_api_key", "Anthropic API key"
    AZURE_OPENAI_API_KEY = "azure_openai_api_key", "Azure OpenAI API key"
    GROQ_API_KEY = "groq_api_key", "Groq API key"
    JIRA_API_TOKEN = "jira_api_token", "Jira API token"
    ADO_PAT = "ado_pat", "Azure DevOps personal access token"


class Secret(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="secrets")
    name = models.CharField(max_length=40, choices=SecretName.choices)
    token = models.TextField(help_text="Fernet-encrypted value")
    last4 = models.CharField(max_length=4, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="unique_secret")]

    @classmethod
    def put(cls, workspace: Workspace, name: str, plaintext: str, user=None) -> Secret:
        obj, _ = cls.objects.update_or_create(
            workspace=workspace,
            name=name,
            defaults={"token": vault.encrypt(plaintext), "last4": vault.last4(plaintext), "updated_by": user},
        )
        return obj

    @classmethod
    def get_value(cls, workspace: Workspace, name: str) -> str:
        obj = cls.objects.filter(workspace=workspace, name=name).first()
        return vault.decrypt(obj.token) if obj else ""

    @property
    def display(self) -> str:
        return vault.masked(self.last4)

    def __str__(self) -> str:
        return f"{self.get_name_display()} ({self.display})"


class ActivityLog(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="activity")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    verb = models.CharField(max_length=60)
    message = models.CharField(max_length=500)
    target_type = models.CharField(max_length=40, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.verb}: {self.message}"


class JobStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    DONE = "done", "Done"
    FAILED = "failed", "Failed"


class Job(models.Model):
    """A unit of background work (generate a plan, run tests, index a document)."""

    workspace = models.ForeignKey(Workspace, null=True, blank=True, on_delete=models.CASCADE, related_name="jobs")
    kind = models.CharField(max_length=40, db_index=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=JobStatus.choices, default=JobStatus.QUEUED, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=1)
    locked_by = models.CharField(max_length=120, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self) -> str:
        return f"Job {self.pk} {self.kind} [{self.status}]"


class WorkerHeartbeat(models.Model):
    worker_id = models.CharField(max_length=120, unique=True)
    hostname = models.CharField(max_length=120)
    pid = models.PositiveIntegerField()
    last_seen = models.DateTimeField(default=timezone.now)
    current_job = models.ForeignKey(Job, null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self) -> str:
        return f"{self.worker_id} (last seen {self.last_seen:%H:%M:%S})"

    def is_alive(self, seconds: int = 30) -> bool:
        return (timezone.now() - self.last_seen).total_seconds() <= seconds
