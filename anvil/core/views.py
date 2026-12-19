from __future__ import annotations

import mimetypes
from collections import Counter
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from anvil.ai.providers import ProviderError, check_connection, config_for_workspace
from anvil.core.activity import log_activity
from anvil.core.forms import (
    AdoSettingsForm,
    AISettingsForm,
    ExecutionSettingsForm,
    JiraSettingsForm,
    MemberForm,
    SecretForm,
)
from anvil.core.middleware import SESSION_KEY
from anvil.core.models import ActivityLog, Job, Membership, Secret, SecretName, WorkspaceSettings
from anvil.core.permissions import require_role
from anvil.core.redirects import safe_next
from anvil.execution.models import CaseResult, Run, is_test_problem, pass_rate
from anvil.integrations.http import IntegrationError
from anvil.planning.models import CaseStatus, TestCase, TestPlan


# ------------------------------------------------------------------ dashboard
@require_role("viewer")
def dashboard(request):
    ws = request.workspace
    cases = TestCase.objects.filter(workspace=ws)
    status_counts = Counter(cases.values_list("status", flat=True))

    latest: dict[int, tuple[str, str]] = {}
    for case_id, status, cause in (
        CaseResult.objects.filter(run__workspace=ws, case__status=CaseStatus.APPROVED)
        .order_by("case_id", "-created_at")
        .values_list("case_id", "status", "confirmed_cause")
    ):
        latest.setdefault(case_id, (status, cause))
    current = Counter("test_problem" if is_test_problem(s, c) else s for s, c in latest.values())
    approved = status_counts.get(CaseStatus.APPROVED, 0)
    rate = pass_rate(latest.values())

    year = date.today().year
    months = [date(year, m, 1) for m in range(1, 13)]

    def monthly(queryset) -> list[int]:
        counts = {
            row["month"].date() if hasattr(row["month"], "date") else row["month"]: row["n"]
            for row in queryset.filter(created_at__year=year)
            .annotate(month=TruncMonth("created_at"))
            .values("month")
            .annotate(n=Count("id"))
        }
        return [counts.get(m, 0) for m in months]

    chart = {
        "labels": [m.strftime("%b") for m in months],
        "plans": monthly(TestPlan.objects.filter(workspace=ws)),
        "cases": monthly(cases),
        "results": {
            "Passed": current.get("passed", 0),
            "Failed": current.get("failed", 0),
            "Test problem": current.get("test_problem", 0),
            "Blocked": current.get("blocked", 0),
            "Error": current.get("error", 0),
            "Not run yet": max(approved - sum(current.values()), 0),
        },
    }
    context = {
        "plan_count": TestPlan.objects.filter(workspace=ws).count(),
        "case_count": cases.count(),
        "status_counts": {label: status_counts.get(value, 0) for value, label in CaseStatus.choices},
        "approved": approved,
        "run_count": Run.objects.filter(workspace=ws).count(),
        "pass_rate": rate,
        "current": current,
        "recent_runs": Run.objects.filter(workspace=ws).select_related("plan")[:6],
        "recent_activity": ActivityLog.objects.filter(workspace=ws).select_related("user")[:8],
        "chart": chart,
        "year": year,
    }
    return render(request, "core/dashboard.html", context)


@login_required
def no_workspace(request):
    if request.workspace is not None:
        return redirect("dashboard")
    return render(request, "core/no_workspace.html")


@login_required
@require_POST
def switch_workspace(request):
    wanted = int(request.POST.get("workspace", "0") or 0)
    if any(ws.pk == wanted for ws in request.workspaces):
        request.session[SESSION_KEY] = wanted
    return redirect(safe_next(request, "dashboard"))


@require_role("viewer")
def activity(request):
    entries = ActivityLog.objects.filter(workspace=request.workspace).select_related("user")
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    return render(request, "core/activity.html", {"page": page})


# ------------------------------------------------------------------- settings
SECTIONS = {
    "ai": AISettingsForm,
    "jira": JiraSettingsForm,
    "ado": AdoSettingsForm,
    "execution": ExecutionSettingsForm,
}
SECRET_GROUPS = {
    "ai": [
        SecretName.OPENAI_API_KEY,
        SecretName.ANTHROPIC_API_KEY,
        SecretName.AZURE_OPENAI_API_KEY,
        SecretName.GROQ_API_KEY,
    ],
    "jira": [SecretName.JIRA_API_TOKEN],
    "ado": [SecretName.ADO_PAT],
}


@require_role("viewer")
def settings_view(request):
    config, _ = WorkspaceSettings.objects.get_or_create(workspace=request.workspace)
    forms_by_section = {name: cls(instance=config, prefix=name) for name, cls in SECTIONS.items()}
    if request.method == "POST":
        if request.workspace_role != "admin" and not request.user.is_superuser:
            messages.error(request, "Only workspace admins can change settings.")
            return redirect("settings")
        section = request.POST.get("section")
        if section not in SECTIONS:
            raise Http404
        form = SECTIONS[section](request.POST, instance=config, prefix=section)
        if form.is_valid():
            form.save()
            log_activity(request.workspace, request.user, "settings.updated", f"Updated {section} settings")
            messages.success(request, "Settings saved.")
            return redirect(f"{request.path}#{section}")
        forms_by_section[section] = form
        messages.error(request, "Please fix the highlighted fields.")
    secrets = {s.name: s for s in Secret.objects.filter(workspace=request.workspace)}
    secret_groups = {
        group: [(name, SecretName(name).label, secrets.get(name)) for name in names]
        for group, names in SECRET_GROUPS.items()
    }
    return render(
        request,
        "core/settings.html",
        {
            "forms": forms_by_section,
            "secret_groups": secret_groups,
            "members": Membership.objects.filter(workspace=request.workspace).select_related("user"),
            "member_form": MemberForm(),
            "browser_channel": settings.ANVIL["BROWSER_CHANNEL"] or "bundled Chromium",
            "headless": settings.ANVIL["HEADLESS"],
        },
    )


@require_role("admin")
@require_POST
def save_secret(request):
    form = SecretForm(request.POST)
    if form.is_valid():
        Secret.put(request.workspace, form.cleaned_data["name"], form.cleaned_data["value"].strip(), request.user)
        label = SecretName(form.cleaned_data["name"]).label
        log_activity(request.workspace, request.user, "secret.saved", f"Saved {label}")
        messages.success(request, f"{label} saved and encrypted.")
    else:
        messages.error(request, "The value must be at least 8 characters.")
    return redirect(safe_next(request, "settings"))


@require_role("admin")
@require_POST
def delete_secret(request, name: str):
    Secret.objects.filter(workspace=request.workspace, name=name).delete()
    messages.success(request, "Secret removed.")
    return redirect("settings")


@require_role("admin")
@require_POST
def test_connection(request, target: str):
    workspace = request.workspace
    try:
        if target == "ai":
            if workspace.config.ai_provider == "rules":
                text = "Built-in rules need no connection."
            else:
                text = check_connection(config_for_workspace(workspace))
        elif target == "jira":
            from anvil.integrations.jira import client_for_workspace as jira_client_for_workspace

            me = jira_client_for_workspace(workspace).myself()
            text = f"Connected to Jira as {me.get('displayName', 'unknown user')}."
        elif target == "ado":
            from anvil.integrations.ado import client_for_workspace as ado_client_for_workspace

            project = ado_client_for_workspace(workspace).check()
            text = f"Connected to Azure DevOps project {project.get('name', '')}."
        else:
            raise Http404
        ok = True
    except (ProviderError, IntegrationError, ValueError) as exc:
        ok, text = False, str(exc)
    return render(request, "core/partials/connection_result.html", {"ok": ok, "text": text})


@require_role("admin")
@require_POST
def add_member(request):
    form = MemberForm(request.POST)
    if form.is_valid():
        user = form.cleaned_data["username"]
        Membership.objects.update_or_create(
            user=user, workspace=request.workspace, defaults={"role": form.cleaned_data["role"]}
        )
        log_activity(
            request.workspace, request.user, "member.saved", f"{user.username} is now {form.cleaned_data['role']}"
        )
        messages.success(request, f"{user.username} saved.")
    else:
        for error in form.errors.values():
            messages.error(request, str(error[0]))
    return redirect("/settings/#members")


@require_role("admin")
@require_POST
def remove_member(request, pk: int):
    membership = get_object_or_404(Membership, pk=pk, workspace=request.workspace)
    if membership.user == request.user:
        messages.error(request, "You cannot remove yourself.")
    else:
        membership.delete()
        messages.success(request, "Member removed.")
    return redirect("/settings/#members")


# ------------------------------------------------------------ jobs & files
@require_role("viewer")
def job_status(request, pk: int):
    job = get_object_or_404(Job, pk=pk, workspace=request.workspace)
    return render(request, "core/partials/job_status.html", {"job": job})


@require_role("viewer")
def evidence(request, path: str):
    """Serve screenshots/traces only to members of the run's workspace."""
    parts = Path(path).parts
    # ".." could climb out of this run's folder into another run's, which may belong
    # to a different workspace, so it is never served.
    if len(parts) < 2 or not parts[0].startswith("run-") or ".." in parts:
        raise Http404
    try:
        run_id = int(parts[0][4:])
    except ValueError as exc:
        raise Http404 from exc
    get_object_or_404(Run, pk=run_id, workspace=request.workspace)
    # The file must sit inside the folder of the run that was just checked, even after
    # symlinks are resolved, not merely somewhere under the evidence root.
    run_root = (Path(settings.MEDIA_ROOT) / "evidence" / f"run-{run_id}").resolve()
    file_path = (run_root / Path(*parts[1:])).resolve()
    if run_root not in file_path.parents or not file_path.is_file():
        raise Http404
    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    as_download = file_path.suffix in {".zip", ".webm"}
    return FileResponse(
        file_path.open("rb"), content_type=content_type, as_attachment=as_download, filename=file_path.name
    )


# --------------------------------------------------------------- errors
def error_403(request, exception=None):
    return render(request, "errors/403.html", {"message": str(exception or "")}, status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)


def healthz(request):
    return HttpResponse("ok", content_type="text/plain")
