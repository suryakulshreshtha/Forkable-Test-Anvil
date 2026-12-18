"""A small, database-backed job queue.

Why not Redis/Celery? One less server to install, and it works the same on SQLite
(laptops) and PostgreSQL (servers). A job is claimed with a compare-and-swap
``UPDATE ... WHERE status='queued'``, so two workers can never take the same job.
"""

from __future__ import annotations

import logging
import os
import socket
import traceback
from collections.abc import Callable
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from anvil.core.models import Job, JobStatus, WorkerHeartbeat

log = logging.getLogger(__name__)

Handler = Callable[[Job], None]
_HANDLERS: dict[str, Handler] = {}


def register(kind: str):
    """Decorator that registers a function as the handler for jobs of *kind*."""

    def decorator(func: Handler) -> Handler:
        _HANDLERS[kind] = func
        return func

    return decorator


def handlers() -> dict[str, Handler]:
    # Import modules that register handlers so the worker knows about them.
    from anvil.execution import services as _execution  # noqa: F401
    from anvil.knowledge import services as _knowledge  # noqa: F401
    from anvil.planning import services as _planning  # noqa: F401

    return dict(_HANDLERS)


def enqueue(kind: str, payload: dict, workspace=None, max_attempts: int = 1) -> Job:
    return Job.objects.create(kind=kind, payload=payload, workspace=workspace, max_attempts=max_attempts)


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def claim_next(worker_id: str) -> Job | None:
    """Atomically take the oldest queued job, or return None."""
    for candidate in Job.objects.filter(status=JobStatus.QUEUED).order_by("created_at", "pk")[:10]:
        taken = Job.objects.filter(pk=candidate.pk, status=JobStatus.QUEUED).update(
            status=JobStatus.RUNNING,
            locked_by=worker_id,
            locked_at=timezone.now(),
            attempts=candidate.attempts + 1,
        )
        if taken == 1:
            candidate.refresh_from_db()
            return candidate
    return None


def run_job(job: Job) -> None:
    handler = handlers().get(job.kind)
    try:
        if handler is None:
            raise LookupError(f"No handler registered for job kind {job.kind!r}")
        handler(job)
    except Exception as exc:  # the worker must survive any job failure
        log.exception("Job %s (%s) failed", job.pk, job.kind)
        retry = job.attempts < job.max_attempts
        Job.objects.filter(pk=job.pk).update(
            status=JobStatus.QUEUED if retry else JobStatus.FAILED,
            error=f"{exc}\n\n{traceback.format_exc()}"[:8000],
            finished_at=None if retry else timezone.now(),
            locked_by="",
            locked_at=None,
        )
        return
    Job.objects.filter(pk=job.pk).update(status=JobStatus.DONE, finished_at=timezone.now(), error="")


def heartbeat(worker_id: str, job: Job | None = None) -> None:
    hostname, _, pid = worker_id.rpartition(":")
    WorkerHeartbeat.objects.update_or_create(
        worker_id=worker_id,
        defaults={
            "hostname": hostname or worker_id,
            "pid": int(pid) if pid.isdigit() else 0,
            "last_seen": timezone.now(),
            "current_job": job,
        },
    )


def recover_stale_jobs() -> int:
    """Re-queue jobs whose worker died mid-run (or fail them if out of attempts)."""
    cutoff = timezone.now() - timedelta(minutes=settings.ANVIL["WORKER_STALE_MINUTES"])
    recovered = 0
    for job in Job.objects.filter(status=JobStatus.RUNNING, locked_at__lt=cutoff):
        alive = WorkerHeartbeat.objects.filter(
            worker_id=job.locked_by, last_seen__gte=timezone.now() - timedelta(minutes=2)
        ).exists()
        if alive:
            continue
        retry = job.attempts < job.max_attempts
        Job.objects.filter(pk=job.pk, status=JobStatus.RUNNING).update(
            status=JobStatus.QUEUED if retry else JobStatus.FAILED,
            error="Worker stopped while running this job.",
            locked_by="",
            locked_at=None,
            finished_at=None if retry else timezone.now(),
        )
        recovered += 1
    return recovered


def work(worker_id: str, *, burst: bool = False, stop=lambda: False, sleep=None) -> int:
    """Process jobs until *stop()* is true. With *burst*, exit once the queue is empty."""
    import time

    sleep = sleep or time.sleep
    processed = 0
    recover_stale_jobs()
    while not stop():
        close_old_connections()
        heartbeat(worker_id)
        job = claim_next(worker_id)
        if job is None:
            if burst:
                break
            sleep(settings.ANVIL["WORKER_POLL_SECONDS"])
            continue
        heartbeat(worker_id, job)
        log.info("Running job %s (%s)", job.pk, job.kind)
        run_job(job)
        processed += 1
        heartbeat(worker_id)
    return processed
