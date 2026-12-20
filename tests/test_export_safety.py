"""The exported pytest file must never turn case text into code.

Titles, URLs, step values and descriptions come from people, AI output and ingested
requirements. The export puts them inside comments, docstrings and string literals;
if any of them could end its comment or close its string, whoever runs the exported
file in CI would run the injected code too.
"""

import ast
import random
from types import SimpleNamespace

import pytest

from anvil.execution.codegen import export_plan

NASTY = [
    '"""',
    "'''",
    "\\",
    "\\N",
    "\n",
    "\r",
    "\r\n",
    "\x0b",
    "\x0c",
    "\u2028",
    "\x85",
    "#",
    '"',
    "'",
    "{",
    "}",
    "    ",
]
INJECTED = '__import__("os").system("id")'


def _export(text: str) -> str:
    steps = [
        {"action": "goto", "url": "/" + text},
        {"action": "fill", "target": {"by": "label", "value": text}, "value": text},
        {"action": "click", "target": {"by": "role", "role": "button", "name": text}},
        {"action": "assert", "check": "text_contains", "target": {"by": "text", "value": text}, "expected": text},
        {"action": "assert", "check": "load_time_under_ms", "expected": text},
        {"action": "manual", "text": text},
        {"action": "click", "target": {"by": "css", "value": "b"}, "description": text},
    ]
    plan = SimpleNamespace(title="Plan " + text, target_url="http://shop.test/" + text)
    case = SimpleNamespace(key="TC-001", title="Case " + text, expected_result="Expected " + text, steps=steps)
    return export_plan(plan, [case])


def _shape(source: str) -> str:
    """The code's structure with every literal blanked, so only real code differs."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            node.value = None
        if isinstance(node, ast.JoinedStr):
            node.values = []
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_tc"):
            node.name = "test_case"
    return ast.dump(tree)


def _calls(source: str) -> list[str]:
    """Calls to __import__() or .system() anywhere in the exported code."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (isinstance(func, ast.Name) and func.id == "__import__") or (
            isinstance(func, ast.Attribute) and func.attr == "system"
        ):
            found.append(ast.unparse(node))
    return found


@pytest.mark.parametrize(
    "text",
    [
        f'"""if({INJECTED})else"""',  # closes the module docstring through the target URL
        f"x\n    {INJECTED}#",  # ends a "# step" comment and continues as code
        f"x\r    {INJECTED}#",
        f'"""\n{INJECTED}\n"""',
        "ends with a backslash \\",
        "\\N{not a name}",
    ],
)
def test_case_text_never_becomes_code(text):
    source = _export(text)
    assert _shape(source) == _shape(_export("plain")), "case text changed the exported code's structure"
    assert _calls(source) == []


def test_random_hostile_text_keeps_the_export_valid_and_unchanged():
    baseline = _shape(_export("plain"))
    rng = random.Random(20261219)
    for _ in range(500):
        text = "x" + "".join(rng.choice([*NASTY, "a", " ", INJECTED]) for _ in range(rng.randint(1, 10)))
        assert _shape(_export(text)) == baseline, repr(text)
