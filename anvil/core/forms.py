from __future__ import annotations

import re

from django import forms
from django.contrib.auth import get_user_model

from anvil.ai.policy import PolicyError, check_model
from anvil.core.models import Role, SecretName, WorkspaceSettings
from anvil.core.urlnorm import URLValidationError, normalize_ado_org_url, normalize_jira_base_url


class AISettingsForm(forms.ModelForm):
    class Meta:
        model = WorkspaceSettings
        fields = [
            "ai_provider",
            "ai_model",
            "azure_endpoint",
            "azure_deployment",
            "azure_api_version",
            "embedding_provider",
        ]
        labels = {
            "ai_provider": "AI provider",
            "ai_model": "Model ID",
            "azure_api_version": "Azure API version",
            "embedding_provider": "Embeddings for the knowledge base",
        }

    def clean(self):
        data = super().clean() or {}
        provider = data.get("ai_provider")
        model = (data.get("ai_model") or "").strip()
        data["ai_model"] = model
        if provider and provider != "rules":
            try:
                check_model(provider, model)
            except PolicyError as exc:
                self.add_error("ai_model", str(exc))
        if provider == "azure_openai" and not (data.get("azure_endpoint") and data.get("azure_deployment")):
            self.add_error("azure_endpoint", "Azure OpenAI needs the endpoint and the deployment name.")
        return data


class JiraSettingsForm(forms.ModelForm):
    class Meta:
        model = WorkspaceSettings
        fields = ["jira_base_url", "jira_email", "jira_project_key", "jira_bug_issue_type", "jira_testcase_issue_type"]
        labels = {
            "jira_base_url": "Jira site URL",
            "jira_email": "Jira account email",
            "jira_project_key": "Project key",
            "jira_bug_issue_type": "Issue type for bugs",
            "jira_testcase_issue_type": "Issue type for test cases",
        }
        help_texts = {"jira_base_url": "Only the site, e.g. https://your-team.atlassian.net"}

    def clean_jira_base_url(self):
        value = self.cleaned_data.get("jira_base_url", "")
        if not value:
            return value
        try:
            return normalize_jira_base_url(value)
        except URLValidationError as exc:
            raise forms.ValidationError(str(exc)) from exc

    def clean_jira_project_key(self):
        value = (self.cleaned_data.get("jira_project_key") or "").strip().upper()
        if value and not re.fullmatch(r"[A-Z][A-Z0-9_]{1,19}", value):
            raise forms.ValidationError("A project key is letters (and digits), starting with a letter, e.g. KAN.")
        return value


class AdoSettingsForm(forms.ModelForm):
    class Meta:
        model = WorkspaceSettings
        fields = ["ado_org_url", "ado_project", "ado_test_plan_id", "ado_test_suite_id"]
        labels = {
            "ado_org_url": "Organization URL",
            "ado_project": "Project name",
            "ado_test_plan_id": "Test plan ID (optional)",
            "ado_test_suite_id": "Test suite ID (optional)",
        }
        help_texts = {"ado_org_url": "e.g. https://dev.azure.com/your-org"}

    def clean_ado_org_url(self):
        value = self.cleaned_data.get("ado_org_url", "")
        if not value:
            return value
        try:
            return normalize_ado_org_url(value)
        except URLValidationError as exc:
            raise forms.ValidationError(str(exc)) from exc


class ExecutionSettingsForm(forms.ModelForm):
    class Meta:
        model = WorkspaceSettings
        fields = ["allowed_target_hosts"]
        labels = {"allowed_target_hosts": "Allowed target hosts"}
        widgets = {
            "allowed_target_hosts": forms.Textarea(attrs={"rows": 4, "placeholder": "staging.example.com\n127.0.0.1"})
        }

    def clean_allowed_target_hosts(self):
        lines = []
        for raw in self.cleaned_data.get("allowed_target_hosts", "").splitlines():
            host = raw.strip().lower()
            if not host:
                continue
            host = re.sub(r"^https?://", "", host).split("/")[0].split(":")[0]
            if not re.fullmatch(r"[a-z0-9.-]+", host):
                raise forms.ValidationError(f"{raw.strip()!r} is not a host name.")
            lines.append(host)
        return "\n".join(dict.fromkeys(lines))


class SecretForm(forms.Form):
    name = forms.ChoiceField(choices=SecretName.choices, widget=forms.HiddenInput)
    value = forms.CharField(
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
        min_length=8,
        max_length=4000,
        label="New value",
    )


class MemberForm(forms.Form):
    username = forms.CharField(max_length=150)
    role = forms.ChoiceField(choices=Role.choices, initial=Role.ENGINEER)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        User = get_user_model()
        try:
            return User.objects.get(username=username)
        except User.DoesNotExist as exc:
            raise forms.ValidationError(
                "No account with that username. An admin can create accounts at /admin/ first."
            ) from exc
