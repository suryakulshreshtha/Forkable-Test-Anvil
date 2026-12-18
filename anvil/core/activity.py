"""One call to write an entry to the workspace activity log."""

from __future__ import annotations

from anvil.core.models import ActivityLog


def log_activity(workspace, user, verb: str, message: str, target=None) -> ActivityLog:
    return ActivityLog.objects.create(
        workspace=workspace,
        user=user if getattr(user, "is_authenticated", False) else None,
        verb=verb[:60],
        message=message[:500],
        target_type=target.__class__.__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "")) if target is not None else "",
    )
