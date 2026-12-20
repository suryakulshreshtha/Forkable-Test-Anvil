"""Validate and normalise URLs typed into Settings and plan forms.

People often paste a whole board or work-item URL where only the site address is
needed. These helpers keep what is needed and explain what went wrong otherwise.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse


class URLValidationError(ValueError):
    pass


_UNSAFE_URL_CHARS = re.compile(r'["`<>\\\s\x00-\x1f\x7f]')


def _require_http(url: str, *, https_only: bool) -> tuple[str, str, str]:
    url = (url or "").strip()
    if not url:
        raise URLValidationError("Enter a URL.")
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise URLValidationError(f"{url!r} is not a web address.")
    if https_only and parsed.scheme != "https":
        raise URLValidationError("This address must start with https://")
    return parsed.scheme, parsed.netloc, parsed.path


def normalize_jira_base_url(url: str) -> str:
    """``https://acme.atlassian.net/jira/software/projects/KAN/boards`` -> ``https://acme.atlassian.net``."""
    scheme, netloc, _ = _require_http(url, https_only=True)
    return f"{scheme}://{netloc}"


def normalize_ado_org_url(url: str) -> str:
    """Keep ``https://dev.azure.com/<org>`` (or ``https://<org>.visualstudio.com``)."""
    scheme, netloc, path = _require_http(url, https_only=True)
    host = netloc.lower()
    if host == "dev.azure.com":
        parts = [p for p in path.split("/") if p]
        if not parts:
            raise URLValidationError("Add your organization name, for example https://dev.azure.com/my-org")
        return f"https://dev.azure.com/{parts[0]}"
    if host.endswith(".visualstudio.com"):
        return f"https://{host}"
    return f"{scheme}://{netloc}"


def normalize_target_url(url: str) -> str:
    """Base URL of the app under test: scheme + host + optional path, no query.

    Without a scheme, local addresses get http:// and everything else https://.
    """
    url = (url or "").strip()
    if url and "://" not in url and re.match(r"^(localhost|127\.|0\.0\.0\.0|\[::1\])", url):
        url = "http://" + url
    # Double quotes, backslashes, angle brackets, spaces and control characters never appear
    # in a real address. Refusing them keeps the URL from being misread by anything
    # that later embeds it, such as the exported pytest file or a bug ticket.
    if _UNSAFE_URL_CHARS.search(url):
        raise URLValidationError("The address has characters a URL cannot contain, such as quotes, spaces or <>.")
    scheme, netloc, path = _require_http(url, https_only=False)
    path = path.rstrip("/")
    return f"{scheme}://{netloc}{path}"


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


# ----------------------------------------------------------- requirement refs
_JIRA_KEY = re.compile(r"\b([A-Z][A-Z0-9_]+-\d+)\b")


def parse_jira_reference(text: str) -> dict:
    """Work out what a pasted Jira reference points to.

    Returns one of::

        {"kind": "issue", "key": "KAN-12"}
        {"kind": "board", "id": 7}
        {"kind": "sprint", "id": 31}
        {"kind": "jql", "jql": "project = KAN AND sprint in openSprints()"}
        {"kind": "filter", "id": 10001}

    A saved-filter link (``...?filter=10001``) becomes a filter reference. An epic is
    an ordinary issue reference; ``fetch_jira_requirements`` adds its child issues.
    """
    text = (text or "").strip()
    if not text:
        raise URLValidationError("Enter a Jira issue key, URL or JQL query.")
    if text.lower().startswith(("http://", "https://")):
        parsed = urlparse(text)
        query = parse_qs(parsed.query)
        for name in ("selectedIssue", "issueKey"):
            if name in query:
                return {"kind": "issue", "key": query[name][0].upper()}
        if "jql" in query:
            return {"kind": "jql", "jql": query["jql"][0]}
        saved = query.get("filter", [""])[0]
        if saved.isdigit():
            return {"kind": "filter", "id": int(saved)}
        if saved:
            raise URLValidationError("That Jira filter link has no filter number. Copy the link of a saved filter.")
        sprint = re.search(r"sprint=(\d+)", parsed.query)
        if sprint:
            return {"kind": "sprint", "id": int(sprint.group(1))}
        browse = re.search(r"/browse/([A-Za-z][A-Za-z0-9_]+-\d+)", parsed.path)
        if browse:
            return {"kind": "issue", "key": browse.group(1).upper()}
        board = re.search(r"/boards/(\d+)", parsed.path)
        if board:
            return {"kind": "board", "id": int(board.group(1))}
        project = re.search(r"/projects/([A-Za-z][A-Za-z0-9_]+)", parsed.path)
        if project:
            return {"kind": "jql", "jql": f"project = {project.group(1).upper()} ORDER BY created DESC"}
        raise URLValidationError("That Jira link does not point to an issue, board, sprint or project.")
    if _JIRA_KEY.fullmatch(text.upper()):
        return {"kind": "issue", "key": text.upper()}
    return {"kind": "jql", "jql": text}


def parse_ado_reference(text: str) -> dict:
    """Work out what a pasted Azure DevOps reference points to.

    Returns ``{"kind": "work_item", "id": 123}``, ``{"kind": "query", "id": "<guid>"}``
    or ``{"kind": "wiql", "wiql": "SELECT ..."}``.
    """
    text = (text or "").strip()
    if not text:
        raise URLValidationError("Enter a work item ID, URL or WIQL query.")
    if text.isdigit():
        return {"kind": "work_item", "id": int(text)}
    if text.lower().startswith(("http://", "https://")):
        parsed = urlparse(text)
        item = re.search(r"/_workitems/edit/(\d+)", parsed.path)
        if item:
            return {"kind": "work_item", "id": int(item.group(1))}
        query = re.search(r"/_queries/query(?:-edit)?/([0-9a-fA-F-]{36})", parsed.path)
        if query:
            return {"kind": "query", "id": query.group(1)}
        workitem_param = parse_qs(parsed.query).get("workitem")
        if workitem_param and workitem_param[0].isdigit():
            return {"kind": "work_item", "id": int(workitem_param[0])}
        raise URLValidationError("That Azure DevOps link does not point to a work item or saved query.")
    if text.upper().startswith("SELECT"):
        return {"kind": "wiql", "wiql": text}
    raise URLValidationError("Use a work item number, a work item or query URL, or a WIQL query.")
