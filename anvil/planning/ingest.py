"""Turn uploaded requirement files and Jira / Azure DevOps references into text."""

from __future__ import annotations

import csv
import io
from pathlib import Path

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx"}
MAX_CHARS = 120_000


class IngestError(ValueError):
    pass


def extract_text(filename: str, data: bytes) -> str:
    """Return the readable text of an uploaded file."""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise IngestError(f"{filename}: only {', '.join(sorted(ALLOWED_EXTENSIONS))} files are supported.")
    try:
        if suffix in {".txt", ".md"}:
            text = data.decode("utf-8", errors="replace")
        elif suffix == ".csv":
            text = _csv_text(data)
        elif suffix == ".pdf":
            text = _pdf_text(data)
        elif suffix == ".docx":
            text = _docx_text(data)
        else:
            text = _xlsx_text(data)
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError(f"{filename}: could not be read ({type(exc).__name__}: {exc}).") from exc
    text = text.strip()
    if not text:
        raise IngestError(f"{filename}: no text found. If it is a scanned PDF, export it with selectable text first.")
    return text[:MAX_CHARS]


def _csv_text(data: bytes) -> str:
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    return "\n".join(" | ".join(cell.strip() for cell in row) for row in rows if any(c.strip() for c in row))


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((page.extract_text() or "") for page in reader.pages)


def _docx_text(data: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def _xlsx_text(data: bytes) -> str:
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    parts: list[str] = []
    for sheet in workbook.worksheets:
        parts.append(f"# Sheet: {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            cells = ["" if value is None else str(value) for value in row]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def fetch_jira_requirements(workspace, reference: str) -> list[tuple[str, str, str]]:
    """Return ``[(reference, title, text), ...]`` for a Jira issue, epic, board, sprint, filter or JQL.

    An epic brings its child issues with it, because the acceptance criteria usually
    live on the stories, not on the epic itself.
    """
    from anvil.core.urlnorm import parse_jira_reference
    from anvil.integrations.jira import client_for_workspace

    client = client_for_workspace(workspace)
    ref = parse_jira_reference(reference)
    if ref["kind"] == "issue":
        issue = client.get_issue(ref["key"])
        issues = [issue]
        if issue.issue_type.lower() == "epic":
            # "parent" covers epic children in team-managed and company-managed projects.
            issues += [child for child in client.search(f"parent = {issue.key} ORDER BY key") if child.key != issue.key]
    elif ref["kind"] == "filter":
        issues = client.search(f"filter = {int(ref['id'])}")
    elif ref["kind"] == "board":
        issues = client.board_issues(ref["id"])
    elif ref["kind"] == "sprint":
        issues = client.sprint_issues(ref["id"])
    else:
        issues = client.search(ref["jql"])
    return [(issue.key, issue.summary, issue.as_requirement_text()) for issue in issues]


def fetch_ado_requirements(workspace, reference: str) -> list[tuple[str, str, str]]:
    from anvil.core.urlnorm import parse_ado_reference
    from anvil.integrations.ado import client_for_workspace

    client = client_for_workspace(workspace)
    ref = parse_ado_reference(reference)
    if ref["kind"] == "work_item":
        items = [client.get_work_item(ref["id"])]
    elif ref["kind"] == "query":
        items = client.run_saved_query(ref["id"])
    else:
        items = client.run_wiql(ref["wiql"])
    return [(f"#{item.id}", item.title, item.as_requirement_text()) for item in items]
