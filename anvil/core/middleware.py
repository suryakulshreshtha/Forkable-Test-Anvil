"""Attach the current workspace and the user's role in it to every request."""

from __future__ import annotations

from anvil.core.models import Membership, Role, Workspace

SESSION_KEY = "anvil_workspace_id"


class WorkspaceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.workspace = None
        request.workspace_role = None
        request.workspaces = []
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            self._attach(request, user)
        return self.get_response(request)

    @staticmethod
    def _attach(request, user) -> None:
        roles: dict[int, str]
        if user.is_superuser:
            workspaces = list(Workspace.objects.all())
            roles = {ws.pk: Role.ADMIN for ws in workspaces}
        else:
            memberships = list(Membership.objects.filter(user=user).select_related("workspace"))
            workspaces = [m.workspace for m in memberships]
            roles = {m.workspace_id: m.role for m in memberships}
        request.workspaces = workspaces
        if not workspaces:
            return
        wanted = request.session.get(SESSION_KEY)
        current = next((ws for ws in workspaces if ws.pk == wanted), workspaces[0])
        request.workspace = current
        request.workspace_role = roles[current.pk]
        request.session[SESSION_KEY] = current.pk
