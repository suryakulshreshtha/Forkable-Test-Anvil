"""Run approved cases of a plan (background job ``run_plan``) and store results."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from anvil.core.activity import log_activity
from anvil.core.models import Job
from anvil.core.queue import enqueue, register
from anvil.execution.engine import CaseOutcome, CaseSpec, Engine
from anvil.execution.models import SUGGESTED_CAUSE, CaseResult, FailureKind, Run, RunStatus
from anvil.execution.options import engine_options
from anvil.execution.threads import stream_from_thread
from anvil.planning.models import CaseStatus, TestCase, TestPlan


def start_run(
    plan: TestPlan,
    user,
    *,
    headless: bool | None = None,
    keep_session: bool = False,
    cases: list[TestCase] | None = None,
) -> Run:
    """Queue a run of the plan's approved cases, or of only *cases* when given."""
    run = Run.objects.create(
        workspace=plan.workspace,
        plan=plan,
        base_url=plan.target_url,
        headless=settings.ANVIL["HEADLESS"] if headless is None else headless,
        keep_session=keep_session,
        case_keys=sorted(case.key for case in cases) if cases else [],
        browser_channel=settings.ANVIL["BROWSER_CHANNEL"],
        created_by=user,
    )
    run.job = enqueue("run_plan", {"run_id": run.pk}, workspace=plan.workspace)
    run.save(update_fields=["job"])
    scope = f"{', '.join(run.case_keys)} in " if run.case_keys else ""
    log_activity(plan.workspace, user, "run.queued", f"Queued run #{run.pk} of {scope}'{plan.title}'", run)
    return run


def run_cases(run: Run):
    """The approved cases this run covers, in key order."""
    cases = run.plan.cases.filter(status=CaseStatus.APPROVED)
    if run.case_keys:
        cases = cases.filter(key__in=run.case_keys)
    return cases.order_by("key")


def fingerprint(case_key: str, failed_step: int | None, failure_kind: str, message: str) -> str:
    """Stable ID for "the same failure". Numbers are ignored, so ports and timings do not matter."""
    normalized = re.sub(r"\d+", "#", message.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()[:300]
    raw = f"{case_key}|{failed_step}|{failure_kind}|{normalized}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _relative(path: str) -> str:
    if not path:
        return ""
    try:
        return str(Path(path).resolve().relative_to(Path(settings.MEDIA_ROOT).resolve())).replace("\\", "/")
    except ValueError:
        return ""


def save_outcome(run: Run, case: TestCase, outcome: CaseOutcome) -> CaseResult:
    kind = outcome.failure_kind
    return CaseResult.objects.create(
        run=run,
        case=case,
        status=outcome.status,
        failure_kind=kind,
        suggested_cause=SUGGESTED_CAUSE.get(FailureKind(kind), "") if kind else "",
        message=outcome.message,
        failed_step=outcome.failed_step,
        step_log=[s.as_dict() for s in outcome.steps],
        duration_ms=outcome.duration_ms,
        console_log="\n".join(outcome.console)[:50_000],
        screenshot=_relative(outcome.screenshot),
        trace=_relative(outcome.trace),
        video=_relative(outcome.video),
        fingerprint=fingerprint(case.key, outcome.failed_step, kind, outcome.message)
        if outcome.status != "passed"
        else "",
    )


def compute_totals(run: Run) -> dict:
    totals = {"passed": 0, "failed": 0, "blocked": 0, "error": 0, "skipped": 0}
    for status in run.results.values_list("status", flat=True):
        totals[status] = totals.get(status, 0) + 1
    totals["total"] = sum(v for k, v in totals.items() if k != "total")
    return totals


@register("run_plan")
def handle_run(job: Job) -> None:
    run = Run.objects.select_related("plan", "workspace__config").get(pk=job.payload["run_id"])
    run.status = RunStatus.RUNNING
    run.started_at = timezone.now()
    run.save(update_fields=["status", "started_at"])
    cases = list(run_cases(run))
    data, secret_keys = run.plan.data_values()
    evidence_dir = Path(settings.MEDIA_ROOT) / "evidence" / f"run-{run.pk}"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    options = engine_options(
        run.workspace,
        run.base_url,
        evidence_dir,
        headless=run.headless,
        channel=run.browser_channel,
        keep_session=run.keep_session,
    )
    by_key = {case.key: case for case in cases}
    specs = [CaseSpec(case.key, case.title, case.steps, data, secret_keys) for case in cases]

    def produce(emit) -> None:
        with Engine(options) as engine:
            for spec in specs:
                emit(engine.run_case(spec))

    try:
        for outcome in stream_from_thread(produce):
            close_old_connections()
            save_outcome(run, by_key[outcome.key], outcome)
            Run.objects.filter(pk=run.pk).update(totals=compute_totals(run))
    except Exception as exc:
        run.status = RunStatus.FAILED
        run.error = f"{type(exc).__name__}: {exc}"[:4000]
        run.finished_at = timezone.now()
        run.totals = compute_totals(run)
        run.save(update_fields=["status", "error", "finished_at", "totals"])
        log_activity(run.workspace, run.created_by, "run.failed", f"Run #{run.pk} could not run: {exc}", run)
        raise
    run.status = RunStatus.FINISHED
    run.finished_at = timezone.now()
    run.totals = compute_totals(run)
    run.save(update_fields=["status", "finished_at", "totals"])
    t = run.totals
    log_activity(
        run.workspace,
        run.created_by,
        "run.finished",
        f"Run #{run.pk}: {t['passed']} passed, {t['failed']} failed, {t['blocked']} blocked, {t['error']} errors",
        run,
    )


def record_manual_result(run: Run, case: TestCase, status: str, notes: str, user) -> CaseResult:
    result, _ = CaseResult.objects.update_or_create(
        run=run,
        case=case,
        defaults={
            "status": status,
            "manual": True,
            "notes": notes,
            "message": notes[:2000] if status != "passed" else "",
            "failure_kind": FailureKind.ASSERTION if status == "failed" else "",
            "suggested_cause": "product_bug" if status == "failed" else "",
            "fingerprint": fingerprint(case.key, None, "manual", notes) if status == "failed" else "",
        },
    )
    Run.objects.filter(pk=run.pk).update(totals=compute_totals(run))
    log_activity(run.workspace, user, "result.manual", f"{case.key} recorded as {status} by hand", result)
    return result
