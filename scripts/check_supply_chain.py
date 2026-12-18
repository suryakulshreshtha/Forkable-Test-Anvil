"""Check installed packages and bundled browser files against supply-chain/policy.json.

    python scripts/check_supply_chain.py            # fail if anything is denied or unreviewed
    python scripts/check_supply_chain.py --report   # print a Markdown table of what is installed

Exit code 0 = clean, 1 = a problem was found (CI fails the build).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

if hasattr(sys.stdout, "reconfigure"):  # never crash on emoji in a non-UTF-8 Windows console
    sys.stdout.reconfigure(errors="replace")
POLICY = ROOT / "supply-chain" / "policy.json"
JS_DENY = re.compile(r"echarts|zrender", re.I)


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def installed() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for dist in distributions():
        meta = dist.metadata
        name = normalize(meta["Name"] or "")
        if not name:
            continue
        found[name] = {
            "version": dist.version,
            "author": (meta.get("Author") or meta.get("Author-email") or "").strip()[:80],
            "license": (meta.get("License-Expression") or meta.get("License") or "").strip()[:40],
        }
    return found


def check(policy: dict, packages: dict[str, dict], root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    allowed = {normalize(k) for k in policy["allowed_packages"]}
    ignored = {normalize(k) for k in policy.get("ignored_packages", [])}
    denied = {normalize(k): v for k, v in policy["denied_packages"].items()}
    patterns = [re.compile(p, re.I) for p in policy.get("denied_name_patterns", [])]
    for name in sorted(packages):
        if name in ignored:
            continue
        if name in denied:
            problems.append(f"DENIED package installed: {name} ({denied[name]})")
        elif any(p.search(name) for p in patterns):
            problems.append(f"DENIED by name pattern: {name}")
        elif name not in allowed:
            problems.append(f"UNREVIEWED package installed: {name} - review it and add it to {POLICY.name}")
    for rel_path in policy.get("vendored_browser_files", {}):
        if not (root / rel_path).is_file():
            problems.append(f"Missing vendored file listed in policy: {rel_path}")
    static = root / "static"
    listed = {(root / p).resolve() for p in policy.get("vendored_browser_files", {})}
    for path in static.rglob("*.js"):
        if "vendor" in path.parts and path.resolve() not in listed:
            problems.append(f"UNREVIEWED vendored file: {path.relative_to(root)}")
        if JS_DENY.search(path.name):
            problems.append(f"DENIED browser library: {path.relative_to(root)}")
    return problems


def report(policy: dict, packages: dict[str, dict]) -> str:
    rows = [
        "| Package | Version | Publisher (from package metadata) | License | Why it is here |",
        "|---|---|---|---|---|",
    ]
    for name, info in sorted(packages.items()):
        entry = policy["allowed_packages"].get(name) or {}
        rows.append(
            f"| {name} | {info['version']} | {info['author'] or entry.get('publisher', '')} | "
            f"{info['license'] or entry.get('license', '')} | {entry.get('why', '')} |"
        )
    return "\n".join(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report", action="store_true", help="print a Markdown table of installed packages")
    args = parser.parse_args()
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    packages = installed()
    if args.report:
        print(report(policy, packages))
        return 0
    problems = check(policy, packages)
    if problems:
        print("❌ Supply-chain check failed:")
        for problem in problems:
            print("  -", problem)
        return 1
    print(f"✅ Supply-chain check passed: {len(packages)} installed packages reviewed, vendored files OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
