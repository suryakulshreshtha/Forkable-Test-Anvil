"""Role checks used by views: viewer < QA engineer < QA lead < workspace admin."""

from __future__ import annotations

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from anvil.core.models import ROLE_RANK, Role


def has_role(request, minimum: str) -> bool:
    if not request.user.is_authenticated:
        return False
    if request.user.is_superuser:
        return True
    role = getattr(request, "workspace_role", None)
    if role is None:
        return False
    return ROLE_RANK[Role(role)] >= ROLE_RANK[Role(minimum)]


def require_role(minimum: str):
    """Decorator: user must be signed in, have a workspace and at least *minimum* role."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.workspace is None:
                return redirect("no_workspace")
            if not has_role(request, minimum):
                raise PermissionDenied(f"This action needs the '{Role(minimum).label}' role or higher.")
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
