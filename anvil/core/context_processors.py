from __future__ import annotations

from django.conf import settings

from anvil import __version__ as ANVIL_VERSION
from anvil.core.models import WorkerHeartbeat
from anvil.core.permissions import has_role


def anvil(request):
    context = {"anvil_version": ANVIL_VERSION, "debug": settings.DEBUG}
    if getattr(request, "user", None) is None or not request.user.is_authenticated:
        return context
    alive = any(hb.is_alive() for hb in WorkerHeartbeat.objects.all()[:20])
    context.update(
        {
            "current_workspace": getattr(request, "workspace", None),
            "all_workspaces": getattr(request, "workspaces", []),
            "workspace_role": getattr(request, "workspace_role", None),
            "worker_alive": alive,
            "can_edit": has_role(request, "engineer"),
            "can_lead": has_role(request, "lead"),
            "can_admin": has_role(request, "admin"),
        }
    )
    return context
