"""Safe handling of the ``next`` address that forms post back."""

from __future__ import annotations

from django.utils.http import url_has_allowed_host_and_scheme


def safe_next(request, default: str) -> str:
    """The form's ``next`` address if it stays on this site, else *default*.

    Without this check a crafted form could send a signed-in user on to another site
    (an open redirect), which phishing pages use to borrow this app's address.
    """
    wanted = request.POST.get("next") or ""
    if wanted and url_has_allowed_host_and_scheme(
        wanted, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return wanted
    return default
