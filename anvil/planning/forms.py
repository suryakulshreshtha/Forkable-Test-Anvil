from __future__ import annotations

import json

from django import forms

from anvil.ai.schema import normalize_data_requirements, validate_steps
from anvil.core.urlnorm import URLValidationError, normalize_target_url
from anvil.planning.ingest import ALLOWED_EXTENSIONS
from anvil.planning.models import Priority, TestCase, TestType


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": ",".join(sorted(ALLOWED_EXTENSIONS))}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, list | tuple):
            return [single(item, initial) for item in data]
        return [single(data, initial)] if data else []


class PlanCreateForm(forms.Form):
    title = forms.CharField(max_length=200, widget=forms.TextInput(attrs={"placeholder": "Checkout release 2.4"}))
    target_url = forms.CharField(
        label="Target URL",
        max_length=500,
        help_text="Address of the app under test. Use a test or staging site, never production.",
        widget=forms.TextInput(attrs={"placeholder": "http://127.0.0.1:8765"}),
    )
    requirements_text = forms.CharField(
        label="Requirements (paste text)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "User story and acceptance criteria..."}),
    )
    files = MultipleFileField(  # type: ignore[assignment]
        # Field name "files" shadows BaseForm.files (the uploaded-file MultiValueDict) only in mypy's
        # static view of the class body; Django's form metaclass moves field declarations into
        # base_fields/fields at class-creation time, so there's no real runtime collision, and
        # renaming it would change the HTML field name and every template/view that references it.
        label="Requirement files",
        required=False,
        help_text="PDF, Word (.docx), Excel (.xlsx), CSV, Markdown or text",
    )
    jira_refs = forms.CharField(
        label="Jira issues, epics, boards, sprints, filters or JQL (one per line)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "KAN-12\nproject = KAN AND sprint in openSprints()"}),
    )
    ado_refs = forms.CharField(
        label="Azure DevOps work items or queries (one per line)",
        required=False,
        widget=forms.Textarea(
            attrs={"rows": 2, "placeholder": "1234\nhttps://dev.azure.com/org/project/_workitems/edit/1234"}
        ),
    )
    instructions = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Focus on sign-in and checkout..."})
    )
    ground_on_live_page = forms.BooleanField(
        required=False, initial=True, label="Open the target page first so locators match real elements"
    )

    def clean_target_url(self):
        try:
            return normalize_target_url(self.cleaned_data["target_url"])
        except URLValidationError as exc:
            raise forms.ValidationError(str(exc)) from exc


class JSONTextField(forms.CharField):
    widget = forms.Textarea

    def prepare_value(self, value):
        if isinstance(value, list | dict):
            return json.dumps(value, indent=2, ensure_ascii=False)
        return value

    def to_python(self, value):
        value = super().to_python(value)
        if not value or not value.strip():
            return []
        try:
            return json.loads(value)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(f"Not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})") from exc


class CaseForm(forms.ModelForm):
    steps = JSONTextField(
        widget=forms.Textarea(attrs={"rows": 18, "class": "code", "spellcheck": "false"}),
        help_text="Steps in the Anvil step format. See the reference below.",
    )
    data_requirements = JSONTextField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4, "class": "code", "spellcheck": "false"}),
        help_text='e.g. [{"key": "username", "secret": false}, {"key": "password", "secret": true}]',
    )
    requirement_refs = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 2}), help_text="One requirement ID or quote per line"
    )
    test_type = forms.ChoiceField(choices=TestType.choices)
    priority = forms.ChoiceField(choices=Priority.choices)

    class Meta:
        model = TestCase
        fields = [
            "title",
            "category",
            "test_type",
            "priority",
            "preconditions",
            "expected_result",
            "requirement_refs",
            "data_requirements",
            "steps",
            "clarification_question",
        ]
        widgets = {
            "preconditions": forms.Textarea(attrs={"rows": 2}),
            "expected_result": forms.Textarea(attrs={"rows": 2}),
            "clarification_question": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial["requirement_refs"] = "\n".join(self.instance.requirement_refs)

    def clean_requirement_refs(self):
        return [
            line.strip()[:200] for line in self.cleaned_data.get("requirement_refs", "").splitlines() if line.strip()
        ][:10]

    def clean_data_requirements(self):
        value = self.cleaned_data.get("data_requirements") or []
        if not isinstance(value, list):
            raise forms.ValidationError("Data requirements must be a JSON list.")
        return normalize_data_requirements(value)

    def clean_steps(self):
        steps = self.cleaned_data.get("steps")
        errors = validate_steps(steps)
        if errors:
            raise forms.ValidationError(
                [f"Step {e.step + 1}: {e.message}" if e.step is not None else e.message for e in errors[:10]]
            )
        return steps


class TestDataForm(forms.Form):
    __test__ = False  # tell pytest this is not a test class

    key = forms.SlugField(max_length=60)
    value = forms.CharField(max_length=2000, widget=forms.PasswordInput(render_value=False), required=False)
    secret = forms.BooleanField(required=False)

    def clean_key(self):
        return self.cleaned_data["key"].lower().replace("-", "_")


class ManualResultForm(forms.Form):
    status = forms.ChoiceField(choices=[("passed", "Passed"), ("failed", "Failed"), ("blocked", "Blocked")])
    notes = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}),
        required=False,
        help_text="What you saw. Required when the case failed.",
    )

    def clean(self):
        data = super().clean() or {}
        if data.get("status") == "failed" and not data.get("notes", "").strip():
            self.add_error("notes", "Describe what went wrong.")
        return data
