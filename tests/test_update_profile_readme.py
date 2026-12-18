"""Tests for scripts/update_profile_readme.py (edits the profile README, no network)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_profile_readme.py"


def load():
    spec = importlib.util.spec_from_file_location("update_profile_readme", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SAMPLE = """\
| 🔬 Latest Build | <ul><li><b><a href="https://github.com/suryakulshreshtha/Forkable-LLM-Using-Python">old</a></li></ul> |
| 📂 Repositories | 15 `Forkable*` repos plus the NotAWatchFace-Garmin watch faces, mapped in the [Repository Index](#-repository-index) below |

| **[ForkablePlaywrightSelfHealer](https://github.com/suryakulshreshtha/ForkablePlaywrightSelfHealer)** | Self-healing Playwright tests written from plain-English specs; repairs broken locators offline, heuristics first with optional local LLM | `Python` `Playwright` |

### 🎓 Learn the fundamentals

ForkablePlaywrightSelfHealer                             →  make it survive the app changing
ForkableInterviewToolkit                                 →  talk about all of it convincingly

**App/Backend** · Node.js · Express · FastAPI · Flask · React · Next.js · Chart.js

- API + UI in one suite — setting state through the API, asserting through the UI
- Multi-team test governance — one shared test plan
"""


def test_apply_edits_matches_all_six_anchors():
    about = load()
    updated, applied, missing = about.apply_edits(SAMPLE)
    assert len(applied) == 6
    assert missing == []
    assert "Forkable-Test-Anvil" in updated
    assert "16 `Forkable*` repos" in updated
    assert "Django" in updated and "htmx" in updated


def test_dry_run_writes_nothing(tmp_path):
    about = load()
    readme = tmp_path / "README.md"
    readme.write_text(SAMPLE, encoding="utf-8")
    code = about.run(readme, dry_run=True, yes=False)
    assert code == 0
    assert readme.read_text(encoding="utf-8") == SAMPLE


def test_declining_the_prompt_writes_nothing(tmp_path):
    about = load()
    readme = tmp_path / "README.md"
    readme.write_text(SAMPLE, encoding="utf-8")
    code = about.run(readme, dry_run=False, yes=False, ask=lambda prompt: "no")
    assert code == 1
    assert readme.read_text(encoding="utf-8") == SAMPLE


def test_yes_applies_the_edits(tmp_path):
    about = load()
    readme = tmp_path / "README.md"
    readme.write_text(SAMPLE, encoding="utf-8")
    code = about.run(readme, dry_run=False, yes=True)
    assert code == 0
    assert "Forkable-Test-Anvil" in readme.read_text(encoding="utf-8")


def test_already_applied_is_a_no_op(tmp_path):
    about = load()
    readme = tmp_path / "README.md"
    readme.write_text(SAMPLE, encoding="utf-8")
    about.run(readme, dry_run=False, yes=True)
    once_applied = readme.read_text(encoding="utf-8")
    code = about.run(readme, dry_run=False, yes=True)
    assert code == 0
    assert readme.read_text(encoding="utf-8") == once_applied


def test_missing_file_reports_an_error(tmp_path):
    about = load()
    code = about.run(tmp_path / "does-not-exist.md", dry_run=True, yes=False)
    assert code == 1
