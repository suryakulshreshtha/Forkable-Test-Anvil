from __future__ import annotations

from collections import OrderedDict

from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from anvil.ai.schema import ACTIONS, CHECKS, TARGET_BY, THROTTLE_PROFILES
from anvil.core.activity import log_activity
from anvil.core.permissions import has_role, require_role
from anvil.core.queue import enqueue
from anvil.core.redirects import safe_next
from anvil.execution.codegen import case_function, export_plan
from anvil.execution.engine import describe_step
from anvil.integrations.http import IntegrationError
from anvil.planning.forms import CaseForm, PlanCreateForm, TestDataForm
from anvil.planning.ingest import IngestError, extract_text, fetch_ado_requirements, fetch_jira_requirements
from anvil.planning.models import (
    CaseStatus,
    PlanStatus,
    RequirementSource,
    SourceKind,
    TestCase,
    TestDataItem,
    TestPlan,
)
from anvil.planning.services import approve_case, lint_and_store, next_case_key


def _plan(request, pk: int) -> TestPlan:
    return get_object_or_404(TestPlan, pk=pk, workspace=request.workspace)


def _case(request, pk: int) -> TestCase:
    return get_object_or_404(TestCase.objects.select_related("plan"), pk=pk, workspace=request.workspace)


# ------------------------------------------------------------------- plans
@require_role("viewer")
def plan_list(request):
    plans = TestPlan.objects.filter(workspace=request.workspace)
    return render(request, "planning/plan_list.html", {"plans": plans})


@require_role("engineer")
def plan_new(request):
    form = PlanCreateForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        sources: list[tuple[SourceKind, str, str, str]] = []
        problems: list[str] = []
        if data["requirements_text"].strip():
            sources.append((SourceKind.MANUAL, "", "Pasted requirements", data["requirements_text"]))
        for upload in data["files"]:
            try:
                sources.append((SourceKind.FILE, upload.name, upload.name, extract_text(upload.name, upload.read())))
            except IngestError as exc:
                problems.append(str(exc))
        for source_kind, field, fetch in (
            (SourceKind.JIRA, "jira_refs", fetch_jira_requirements),
            (SourceKind.ADO, "ado_refs", fetch_ado_requirements),
        ):
            for line in [x.strip() for x in data[field].splitlines() if x.strip()]:
                try:
                    for reference, title, text in fetch(request.workspace, line):
                        sources.append((source_kind, reference, title, text))
                except (IntegrationError, ValueError) as exc:
                    problems.append(f"{line}: {exc}")
        if problems:
            for problem in problems:
                form.add_error(None, problem)
        else:
            with transaction.atomic():
                plan = TestPlan.objects.create(
                    workspace=request.workspace,
                    title=data["title"],
                    target_url=data["target_url"],
                    instructions=data["instructions"],
                    ground_on_live_page=data["ground_on_live_page"],
                    created_by=request.user,
                    status=PlanStatus.GENERATING,
                )
                for kind, reference, title, text in sources:
                    RequirementSource.objects.create(
                        plan=plan, kind=kind, reference=reference[:500], title=title[:300], text=text
                    )
                plan.job = enqueue("generate_plan", {"plan_id": plan.pk}, workspace=request.workspace)
                plan.save(update_fields=["job"])
            log_activity(request.workspace, request.user, "plan.created", f"Created plan '{plan.title}'", plan)
            messages.success(request, "Plan created. Test cases are being generated...")
            return redirect(plan)
    return render(request, "planning/plan_new.html", {"form": form})


@require_role("viewer")
def plan_detail(request, pk: int):
    plan = _plan(request, pk)
    cases = list(plan.cases.all())
    groups: OrderedDict[str, list[TestCase]] = OrderedDict()
    for case in sorted(cases, key=lambda c: (c.category, c.key)):
        groups.setdefault(case.category, []).append(case)
    needed: dict[str, dict] = {}
    for case in cases:
        if case.status != CaseStatus.REJECTED:
            for item in case.data_requirements:
                needed.setdefault(item["key"], item)
    items = {item.key: item for item in plan.data_items.all()}
    data_rows = [
        {
            "key": key,
            "secret": req.get("secret", False),
            "description": req.get("description", ""),
            "item": items.get(key),
        }
        for key, req in sorted(needed.items())
    ] + [
        {"key": key, "secret": item.is_secret, "description": "", "item": item}
        for key, item in sorted(items.items())
        if key not in needed
    ]
    counts = {value: sum(1 for c in cases if c.status == value) for value, _ in CaseStatus.choices}
    clean_drafts = sum(1 for c in cases if c.status == CaseStatus.DRAFT and not c.lint_errors)
    return render(
        request,
        "planning/plan_detail.html",
        {
            "plan": plan,
            "groups": groups,
            "case_total": len(cases),
            "counts": counts,
            "clean_drafts": clean_drafts,
            "data_rows": data_rows,
            "runs": plan.runs.all()[:10],
            "sources": plan.sources.all(),
            "cfg": request.workspace.config,
        },
    )


@require_role("viewer")
def plan_status(request, pk: int):
    plan = _plan(request, pk)
    if plan.status != PlanStatus.GENERATING:
        response = HttpResponse()
        response["HX-Refresh"] = "true"
        return response
    return render(request, "planning/partials/plan_status.html", {"plan": plan})


@require_role("lead")
@require_POST
def plan_approve_clean(request, pk: int):
    plan = _plan(request, pk)
    approved = 0
    for case in plan.cases.filter(status=CaseStatus.DRAFT):
        if approve_case(case, request.user):
            approved += 1
    log_activity(
        request.workspace, request.user, "cases.approved", f"Approved {approved} cases in '{plan.title}'", plan
    )
    messages.success(request, f"Approved {approved} case(s) with no lint errors. Review the rest one by one.")
    return redirect(plan)


@require_role("engineer")
@require_POST
def plan_data(request, pk: int):
    plan = _plan(request, pk)
    form = TestDataForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Test data key must use letters, numbers and underscores.")
        return redirect(plan.get_absolute_url() + "#data")
    key = form.cleaned_data["key"]
    item = TestDataItem.objects.filter(plan=plan, key=key).first() or TestDataItem(plan=plan, key=key)
    if request.POST.get("delete"):
        if item.pk:
            item.delete()
        messages.success(request, f"Removed '{key}'.")
        return redirect(plan.get_absolute_url() + "#data")
    value = form.cleaned_data["value"]
    if not value and item.pk:
        messages.info(request, f"'{key}' unchanged (leave blank to keep the current value).")
        return redirect(plan.get_absolute_url() + "#data")
    item.set_value(value, form.cleaned_data["secret"])
    item.save()
    log_activity(request.workspace, request.user, "data.saved", f"Saved test data '{key}' for '{plan.title}'", plan)
    messages.success(request, f"Saved '{key}'" + (" (encrypted)." if item.is_secret else "."))
    return redirect(plan.get_absolute_url() + "#data")


@require_role("viewer")
def plan_export(request, pk: int):
    plan = _plan(request, pk)
    cases = plan.cases.filter(status=CaseStatus.APPROVED).order_by("key")
    filename = f"test_{slugify(plan.title).replace('-', '_')[:40] or 'anvil'}.py"
    response = HttpResponse(export_plan(plan, cases, filename), content_type="text/x-python; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@require_role("lead")
@require_POST
def plan_push(request, pk: int, tracker: str):
    from anvil.integrations.push import push_to_ado, push_to_jira

    plan = _plan(request, pk)
    pusher = {"jira": push_to_jira, "ado": push_to_ado}.get(tracker)
    if pusher is None:
        raise Http404
    try:
        report = pusher(plan, request.user)
    except (IntegrationError, ValueError) as exc:
        messages.error(request, f"Push failed: {exc}")
    else:
        messages.success(request, f"Pushed {len(report.created)} case(s); {len(report.skipped)} already pushed.")
    return redirect(plan)


@require_role("lead")
@require_POST
def plan_delete(request, pk: int):
    plan = _plan(request, pk)
    title = plan.title
    plan.delete()
    log_activity(request.workspace, request.user, "plan.deleted", f"Deleted plan '{title}'")
    messages.success(request, f"Deleted '{title}'.")
    return redirect("plan_list")


# ------------------------------------------------------------------- cases
def _reference_context() -> dict:
    return {
        "ref_actions": list(ACTIONS),
        "ref_checks": list(CHECKS),
        "ref_targets": list(TARGET_BY),
        "ref_profiles": list(THROTTLE_PROFILES),
    }


@require_role("viewer")
def case_edit(request, pk: int):
    case = _case(request, pk)
    can_edit = has_role(request, "engineer")
    form = CaseForm(request.POST or None, instance=case)
    if request.method == "POST":
        if not can_edit:
            messages.error(request, "Viewers cannot edit cases.")
            return redirect(case)
        if form.is_valid():
            case = form.save(commit=False)
            lint_and_store(case)
            action = request.POST.get("action", "save")
            if case.status == CaseStatus.APPROVED:
                case.status = CaseStatus.DRAFT
                case.approved_by = None
                case.approved_at = None
            if action == "save_clarified" and case.status == CaseStatus.NEEDS_CLARIFICATION:
                case.status = CaseStatus.DRAFT
            case.save()
            if action == "approve":
                if not has_role(request, "lead"):
                    messages.warning(request, "Saved. A QA lead must approve it.")
                elif approve_case(case, request.user):
                    log_activity(request.workspace, request.user, "case.approved", f"Approved {case.key}", case)
                    messages.success(request, f"{case.key} saved and approved.")
                    return redirect(case.plan)
                else:
                    messages.error(request, "Saved, but not approved: fix the lint errors first.")
            else:
                messages.success(request, f"{case.key} saved. Status: {case.get_status_display()}.")
            return redirect(case)
        messages.error(request, "Please fix the highlighted fields.")
    steps_view = [
        {"n": i + 1, "text": describe_step(step), "action": step.get("action")}
        for i, step in enumerate(case.steps if isinstance(case.steps, list) else [])
    ]
    context = {"case": case, "form": form, "steps_view": steps_view, "can_edit_case": can_edit, **_reference_context()}
    return render(request, "planning/case_edit.html", context)


@require_role("engineer")
def case_new(request, plan_pk: int):
    plan = _plan(request, plan_pk)
    case = TestCase.objects.create(
        plan=plan,
        workspace=plan.workspace,
        key=next_case_key(plan),
        title="New test case",
        steps=[{"action": "goto", "url": "/"}],
        expected_result="",
        origin="manual",
    )
    lint_and_store(case)
    case.save()
    return redirect(case)


@require_role("lead")
@require_POST
def case_set_status(request, pk: int, status: str):
    case = _case(request, pk)
    if status == "approved":
        if approve_case(case, request.user):
            messages.success(request, f"{case.key} approved.")
        else:
            messages.error(request, f"{case.key} has lint errors and cannot be approved yet.")
    elif status in {CaseStatus.REJECTED, CaseStatus.DRAFT}:
        case.status = status
        case.approved_by = None
        case.approved_at = None
        case.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
        messages.success(request, f"{case.key} set to {case.get_status_display()}.")
    else:
        raise Http404
    log_activity(request.workspace, request.user, f"case.{status}", f"{case.key} -> {status}", case)
    return redirect(safe_next(request, case.plan.get_absolute_url()))


@require_role("viewer")
def case_script(request, pk: int):
    case = _case(request, pk)
    return HttpResponse(case_function(case), content_type="text/plain; charset=utf-8")
