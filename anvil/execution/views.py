from __future__ import annotations

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from anvil.core.activity import log_activity
from anvil.core.permissions import require_role
from anvil.execution.models import CaseResult, Cause, ResultStatus, Run, RunStatus, Tracker
from anvil.execution.services import record_manual_result, start_run
from anvil.integrations.http import IntegrationError
from anvil.planning.forms import ManualResultForm
from anvil.planning.models import CaseStatus, TestPlan


def _run(request, pk: int) -> Run:
    return get_object_or_404(Run.objects.select_related("plan"), pk=pk, workspace=request.workspace)


def _result(request, pk: int) -> CaseResult:
    return get_object_or_404(
        CaseResult.objects.select_related("run__plan", "case"), pk=pk, run__workspace=request.workspace
    )


@require_role("engineer")
@require_POST
def run_plan(request, pk: int):
    plan = get_object_or_404(TestPlan, pk=pk, workspace=request.workspace)
    approved = plan.cases.filter(status=CaseStatus.APPROVED).count()
    if not approved:
        messages.error(request, "Approve at least one case before running the plan.")
        return redirect(plan)
    headless = request.POST.get("headed") != "1"
    run = start_run(plan, request.user, headless=headless)
    messages.success(request, f"Run #{run.pk} queued with {approved} approved case(s).")
    return redirect(run)


@require_role("viewer")
def run_list(request):
    runs = Run.objects.filter(workspace=request.workspace).select_related("plan", "created_by")[:100]
    return render(request, "execution/run_list.html", {"runs": runs})


def _run_context(run: Run) -> dict:
    results = list(run.results.select_related("case").order_by("case__key"))
    done = {r.case_id for r in results}
    pending = (
        list(run.plan.cases.filter(status=CaseStatus.APPROVED).exclude(pk__in=done).order_by("key"))
        if run.status in {RunStatus.QUEUED, RunStatus.RUNNING}
        else []
    )
    totals = run.totals or {}
    decided = totals.get("passed", 0) + totals.get("failed", 0)
    return {
        "run": run,
        "results": results,
        "pending": pending,
        "pass_rate": round(100 * totals.get("passed", 0) / decided) if decided else None,
        "live": run.status in {RunStatus.QUEUED, RunStatus.RUNNING},
    }


@require_role("viewer")
def run_detail(request, pk: int):
    run = _run(request, pk)
    return render(request, "execution/run_detail.html", _run_context(run))


@require_role("viewer")
def run_progress(request, pk: int):
    run = _run(request, pk)
    context = _run_context(run)
    response = render(request, "execution/partials/run_progress.html", context)
    if not context["live"]:
        response["HX-Refresh"] = "true"
    return response


@require_role("viewer")
def result_detail(request, pk: int):
    result = _result(request, pk)
    return render(
        request,
        "execution/result_detail.html",
        {
            "result": result,
            "causes": Cause.choices[1:],
            "trackers": Tracker.choices,
            "manual_form": ManualResultForm(initial={"status": result.status, "notes": result.notes}),
            "cfg": request.workspace.config,
        },
    )


@require_role("engineer")
@require_POST
def result_cause(request, pk: int):
    result = _result(request, pk)
    cause = request.POST.get("cause", "")
    if cause not in {value for value, _ in Cause.choices}:
        raise Http404
    result.confirmed_cause = cause
    result.confirmed_by = request.user
    result.save(update_fields=["confirmed_cause", "confirmed_by"])
    log_activity(
        request.workspace,
        request.user,
        "result.cause",
        f"{result.case.key} in run #{result.run_id} marked as {result.get_confirmed_cause_display()}",
        result,
    )
    messages.success(request, f"Marked as: {result.get_confirmed_cause_display()}.")
    return redirect(result)


@require_role("lead")
@require_POST
def result_file_bug(request, pk: int, tracker: str):
    from anvil.integrations.bugs import file_bug

    result = _result(request, pk)
    if tracker not in {Tracker.JIRA, Tracker.ADO}:
        raise Http404
    try:
        link = file_bug(result, tracker, request.user)
    except (IntegrationError, ValueError) as exc:
        messages.error(request, f"Could not file the bug: {exc}")
    else:
        if link.reused_existing:
            messages.info(request, f"An open bug with the same failure already exists: {link.external_id}. Linked it.")
        else:
            messages.success(request, f"Filed {link.external_id} with {link.attachments} attachment(s).")
    return redirect(result)


@require_role("engineer")
@require_POST
def result_manual(request, pk: int):
    result = _result(request, pk)
    form = ManualResultForm(request.POST)
    if form.is_valid():
        record_manual_result(
            result.run, result.case, form.cleaned_data["status"], form.cleaned_data["notes"], request.user
        )
        messages.success(request, "Manual result recorded.")
    else:
        for errors in form.errors.values():
            messages.error(request, str(errors[0]))
    return redirect(result)


@require_role("viewer")
def bugs(request):
    failed = (
        CaseResult.objects.filter(run__workspace=request.workspace, status=ResultStatus.FAILED)
        .select_related("case", "run__plan")
        .prefetch_related("bugs")
        .order_by("-created_at")[:200]
    )
    to_review = [r for r in failed if not r.confirmed_cause]
    confirmed = [r for r in failed if r.confirmed_cause == Cause.PRODUCT_BUG]
    others = [r for r in failed if r.confirmed_cause and r.confirmed_cause != Cause.PRODUCT_BUG]
    return render(
        request,
        "execution/bugs.html",
        {
            "to_review": to_review,
            "confirmed": confirmed,
            "others": others,
            "cfg": request.workspace.config,
        },
    )


@require_role("viewer")
def result_console(request, pk: int):
    result = _result(request, pk)
    return HttpResponse(result.console_log or "(no console output)", content_type="text/plain; charset=utf-8")
