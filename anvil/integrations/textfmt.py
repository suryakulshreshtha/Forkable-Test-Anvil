"""Convert between plain text, Atlassian Document Format (Jira), HTML (Azure DevOps)
and the Azure DevOps test-steps XML."""

from __future__ import annotations

import html
from html.parser import HTMLParser
from xml.sax.saxutils import escape


# ------------------------------------------------------------------ ADF
def adf_to_text(node) -> str:
    """Flatten an ADF document (Jira Cloud rich text) into plain text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_to_text(child) for child in node)
    kind = node.get("type")
    if kind == "text":
        return node.get("text", "")
    if kind == "hardBreak":
        return "\n"
    if kind in {"mention", "emoji"}:
        return node.get("attrs", {}).get("text", "")
    inner = adf_to_text(node.get("content", []))
    if kind in {"paragraph", "heading", "codeBlock", "blockquote"}:
        return inner.strip() + "\n\n"
    if kind == "listItem":
        return "- " + inner.strip() + "\n"
    if kind in {"bulletList", "orderedList"}:
        return inner + "\n"
    if kind == "tableRow":
        return " | ".join(adf_to_text(cell.get("content", [])).strip() for cell in node.get("content", [])) + "\n"
    return inner


def _text(value: str) -> dict:
    return {"type": "text", "text": value}


def adf_document(sections: list[tuple[str, list[str] | str]]) -> dict:
    """Build an ADF doc from ``[(heading, paragraph_or_numbered_items), ...]``."""
    content: list[dict] = []
    for heading, body in sections:
        if heading:
            content.append({"type": "heading", "attrs": {"level": 3}, "content": [_text(heading)]})
        if isinstance(body, list):
            if body:
                content.append(
                    {
                        "type": "orderedList",
                        "content": [
                            {"type": "listItem", "content": [{"type": "paragraph", "content": [_text(item)]}]}
                            for item in body
                        ],
                    }
                )
        elif body:
            for paragraph in body.split("\n\n"):
                if paragraph.strip():
                    content.append({"type": "paragraph", "content": [_text(paragraph.strip())]})
    return {"type": "doc", "version": 1, "content": content}


# ------------------------------------------------------------------ HTML
class _TextExtractor(HTMLParser):
    BLOCKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.parts.append("\n- ")
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def html_to_text(markup: str) -> str:
    if not markup:
        return ""
    parser = _TextExtractor()
    parser.feed(markup)
    text = html.unescape("".join(parser.parts))
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line.strip()).strip()


def html_sections(sections: list[tuple[str, list[str] | str]]) -> str:
    out: list[str] = []
    for heading, body in sections:
        if heading:
            out.append(f"<h3>{html.escape(heading)}</h3>")
        if isinstance(body, list):
            if body:
                out.append("<ol>" + "".join(f"<li>{html.escape(item)}</li>" for item in body) + "</ol>")
        elif body:
            out.append("".join(f"<p>{html.escape(p)}</p>" for p in body.split("\n\n") if p.strip()))
    return "".join(out)


# --------------------------------------------------------- ADO test steps
def ado_steps_xml(steps: list[tuple[str, str]]) -> str:
    """``[(action, expected), ...]`` -> value for ``Microsoft.VSTS.TCM.Steps``."""
    parts = [f'<steps id="0" last="{len(steps) + 1}">']
    for number, (action, expected) in enumerate(steps, start=2):
        kind = "ValidateStep" if expected else "ActionStep"
        parts.append(
            f'<step id="{number}" type="{kind}">'
            f'<parameterizedString isformatted="true">{escape(html.escape(action))}</parameterizedString>'
            f'<parameterizedString isformatted="true">{escape(html.escape(expected))}</parameterizedString>'
            "<description/></step>"
        )
    parts.append("</steps>")
    return "".join(parts)
