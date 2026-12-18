"""Add Forkable-Test-Anvil to the SuryaKulshreshtha/SuryaKulshreshtha profile README.

Run this from inside your LOCAL CLONE of the profile repo (the one named exactly
like your GitHub username — https://github.com/suryakulshreshtha/suryakulshreshtha),
not from inside Forkable-Test-Anvil:

    git clone https://github.com/suryakulshreshtha/suryakulshreshtha.git
    cd suryakulshreshtha
    python3 /path/to/Forkable-Test-Anvil/scripts/update_profile_readme.py

It edits six spots in README.md:
  1. "Latest Build" row  — adds Forkable-Test-Anvil at the top of the list
  2. "Repositories" row  — 15 -> 16
  3. "Start here" table  — adds a row, next to ForkablePlaywrightSelfHealer
  4. Suggested reading order — adds a line
  5. Stack -> App/Backend — adds Django and htmx
  6. "What I work on"    — adds a bullet

Shows a unified diff, then asks you to type "yes" before touching the file.
No network calls, no token needed — this only edits the file on disk. Push it yourself:

    git add README.md
    git commit -m "docs: add Forkable-Test-Anvil"
    git push

    python3 scripts/update_profile_readme.py --dry-run   # preview only
"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")

# Each entry: (unique anchor text in the current file, replacement text).
# If an anchor is missing (file already edited, or structure changed upstream),
# that one edit is skipped and reported — the others still apply.
EDITS: list[tuple[str, str]] = [
    (
        '| 🔬 Latest Build | <ul><li><b><a href="https://github.com/suryakulshreshtha/Forkable-LLM-Using-Python">',
        "| 🔬 Latest Build | <ul>"
        '<li><b><a href="https://github.com/suryakulshreshtha/Forkable-Test-Anvil">Forkable-Test-Anvil</a></b> '
        "— an AI-assisted test orchestrator: plan test cases from requirements, generate Playwright steps with "
        "an offline rules engine or an AI provider, run them with screenshots and traces as evidence, then file "
        "de-duplicated Jira and Azure DevOps bugs automatically. Django + htmx + Playwright Python, no Chinese "
        "models or services, 98 tests. Commands for macOS and Windows.</li>"
        '<li><b><a href="https://github.com/suryakulshreshtha/Forkable-LLM-Using-Python">',
    ),
    (
        "| 📂 Repositories | 15 `Forkable*` repos plus the NotAWatchFace-Garmin watch faces, "
        "mapped in the [Repository Index](#-repository-index) below |",
        "| 📂 Repositories | 16 `Forkable*` repos plus the NotAWatchFace-Garmin watch faces, "
        "mapped in the [Repository Index](#-repository-index) below |",
    ),
    (
        "| **[ForkablePlaywrightSelfHealer](https://github.com/suryakulshreshtha/ForkablePlaywrightSelfHealer)** "
        "| Self-healing Playwright tests written from plain-English specs; repairs broken locators offline, "
        "heuristics first with optional local LLM | `Python` `Playwright` |\n\n"
        "### 🎓 Learn the fundamentals",
        "| **[ForkablePlaywrightSelfHealer](https://github.com/suryakulshreshtha/ForkablePlaywrightSelfHealer)** "
        "| Self-healing Playwright tests written from plain-English specs; repairs broken locators offline, "
        "heuristics first with optional local LLM | `Python` `Playwright` |\n"
        "| **[Forkable-Test-Anvil](https://github.com/suryakulshreshtha/Forkable-Test-Anvil)** | AI-assisted test "
        "orchestrator — plan cases from requirements, generate Playwright steps (offline rules engine or an AI "
        "provider), run them with screenshots and traces as evidence, file de-duplicated Jira/Azure DevOps bugs "
        "| `Python` `Django` `Playwright` `htmx` |\n\n"
        "### 🎓 Learn the fundamentals",
    ),
    (
        "ForkablePlaywrightSelfHealer                             →  make it survive the app changing\n"
        "ForkableInterviewToolkit",
        "ForkablePlaywrightSelfHealer                             →  make it survive the app changing\n"
        "Forkable-Test-Anvil                                      →  plan, generate and run the suite, "
        "then file the bugs it finds\n"
        "ForkableInterviewToolkit",
    ),
    (
        "**App/Backend** · Node.js · Express · FastAPI · Flask · React · Next.js · Chart.js",
        "**App/Backend** · Node.js · Express · FastAPI · Flask · Django · htmx · React · Next.js · Chart.js",
    ),
    (
        "- API + UI in one suite — setting state through the API, asserting through the UI\n"
        "- Multi-team test governance",
        "- API + UI in one suite — setting state through the API, asserting through the UI\n"
        "- Test orchestration end to end — requirements in, reviewed test cases, generated Playwright steps, "
        "runs with evidence, de-duplicated bugs filed straight into Jira and Azure DevOps "
        "(Forkable-Test-Anvil)\n"
        "- Multi-team test governance",
    ),
]


def apply_edits(text: str) -> tuple[str, list[str], list[str]]:
    applied, missing = [], []
    for anchor, replacement in EDITS:
        label = anchor.splitlines()[0][:70] + " ..."
        if anchor in text:
            text = text.replace(anchor, replacement, 1)
            applied.append(label)
        elif replacement not in text:
            # Neither the old nor the new text is there: the file doesn't match what
            # this script expects at that spot (already hand-edited, or structure changed).
            missing.append(label)
        # else: this edit was already applied in an earlier run - nothing to do, no warning.
    return text, applied, missing


def run(path: Path, dry_run: bool, yes: bool, ask=input) -> int:
    if not path.is_file():
        print(f"❌ {path} not found. Run this from inside your clone of the profile repo.")
        return 1
    original = path.read_text(encoding="utf-8")
    updated, applied, missing = apply_edits(original)

    if missing:
        print(f"⚠️  {len(missing)} edit(s) skipped — the file doesn't match what was expected there:")
        for m in missing:
            print("   -", m)
    if not applied:
        print("\n✅ Nothing to change (already applied, or nothing matched).")
        return 0 if not missing else 2

    diff = "\n".join(
        difflib.unified_diff(
            original.splitlines(),
            updated.splitlines(),
            fromfile="README.md (current)",
            tofile="README.md (new)",
            lineterm="",
        )
    )
    print(f"\n📋 {len(applied)} change(s) to {path}:\n")
    print(diff)

    if dry_run:
        print("\n🧪 Dry run: nothing was changed.")
        return 0
    if not yes and ask("\nType yes to write these changes to README.md: ").strip().lower() != "yes":
        print("❎ Cancelled. Nothing was changed.")
        return 1

    path.write_text(updated, encoding="utf-8")
    print(f"\n🎉 Wrote {path}. Now review it, then:")
    print('   git add README.md && git commit -m "docs: add Forkable-Test-Anvil" && git push')
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--readme", default="README.md", help="path to the profile README (default: ./README.md)")
    parser.add_argument("--dry-run", action="store_true", help="preview only, change nothing")
    parser.add_argument("--yes", action="store_true", help="apply without asking (for automation)")
    args = parser.parse_args()
    return run(Path(args.readme), args.dry_run, args.yes)


if __name__ == "__main__":
    sys.exit(main())
