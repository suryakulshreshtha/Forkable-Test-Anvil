"""Set the GitHub repository's About description (bio) and topics (hashtags) in one go.

Shows exactly what will change, then asks you to type "yes" before touching anything.

    python scripts/github_about.py                     # pick a bio, preview, confirm
    python scripts/github_about.py --bio short         # use the short bio
    python scripts/github_about.py --bio detailed      # use the detailed bio
    python scripts/github_about.py --bio "Your text"   # use your own text
    python scripts/github_about.py --dry-run           # preview only, change nothing

Needs a GitHub token, looked up in this order:
  1. the GITHUB_TOKEN or GH_TOKEN environment variable
  2. the GitHub CLI, if installed and signed in (`gh auth token`)
  3. a hidden prompt (the token is never printed or saved)

Token permissions: a fine-grained token with Repository access = this repository and
Repository permissions → Administration: Read and write; or a classic token with the
`public_repo` scope (public repository) or `repo` scope (private repository).

Uses only the Python standard library, so it runs inside or outside the virtual environment.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

if hasattr(sys.stdout, "reconfigure"):  # never crash on emoji in a non-UTF-8 Windows console
    sys.stdout.reconfigure(errors="replace")

DEFAULT_REPO = "suryakulshreshtha/Forkable-Test-Anvil"
API = "https://api.github.com"

BIOS = {
    "short": (
        "Plan, generate, run and track web tests in one Python workspace: "
        "Playwright runs, real assertions, evidence, Jira and Azure DevOps bugs."
    ),
    "detailed": (
        "Open-source QA workspace: requirements → reviewed test cases → Playwright runs with "
        "screenshots and traces → de-duplicated Jira and Azure DevOps bugs. Python + Django."
    ),
}

TOPICS = [
    "test-automation",
    "playwright",
    "playwright-python",
    "python",
    "django",
    "htmx",
    "qa",
    "quality-assurance",
    "sdet",
    "e2e-testing",
    "web-testing",
    "test-management",
    "test-case-generation",
    "regression-testing",
    "pytest",
    "jira",
    "azure-devops",
    "bug-tracking",
    "supply-chain-security",
    "developer-tools",
]

TOPIC_RULE = re.compile(r"^[a-z0-9][a-z0-9-]{0,49}$")


class GitHubError(RuntimeError):
    pass


# ------------------------------------------------------------------ helpers
def validate_topics(topics: list[str]) -> list[str]:
    """GitHub rules: lowercase letters, numbers and hyphens, 50 characters or less, at most 20 topics."""
    problems = [t for t in topics if not TOPIC_RULE.match(t)]
    if problems:
        raise ValueError(f"Invalid topic name(s): {', '.join(problems)}")
    if len(topics) > 20:
        raise ValueError(f"GitHub allows at most 20 topics, got {len(topics)}")
    if len(set(topics)) != len(topics):
        raise ValueError("Topics contain duplicates")
    return topics


def ssl_context() -> ssl.SSLContext:
    """Certificates: SSL_CERT_FILE / REQUESTS_CA_BUNDLE (company proxies), else certifi, else the system store."""
    for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
        path = os.environ.get(name, "").strip()
        if path and os.path.isfile(path):
            return ssl.create_default_context(cafile=path)
    try:
        import certifi  # installed with the project's requirements

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def repo_from_git_remote() -> str | None:
    git = shutil.which("git")
    if not git:
        return None
    try:
        url = subprocess.run(
            [git, "remote", "get-url", "origin"], capture_output=True, text=True, timeout=10, check=True
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return None
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    return match.group(1) if match else None


def find_token() -> str:
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(name, "").strip():
            print(f"🔑 Using the token from {name}.")
            return os.environ[name].strip()
    gh = shutil.which("gh")
    if gh:
        try:
            token = subprocess.run(
                [gh, "auth", "token"], capture_output=True, text=True, timeout=15, check=True
            ).stdout.strip()
            if token:
                print("🔑 Using your GitHub CLI sign-in.")
                return token
        except (subprocess.SubprocessError, OSError):
            pass
    token = getpass.getpass("🔑 Paste a GitHub token (typing is hidden): ").strip()
    if not token:
        raise GitHubError("No token given.")
    return token


# --------------------------------------------------------------------- API
class GitHub:
    def __init__(self, token: str, opener=None):
        self.token = token
        self.context = ssl_context()
        self.opener = opener or urllib.request.urlopen

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(  # noqa: S310 - fixed https://api.github.com URL
            f"{API}{path}",
            data=data,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "User-Agent": "forkable-test-anvil-about-script",
            },
        )
        try:
            with self.opener(request, context=self.context, timeout=30) as response:
                text = response.read().decode("utf-8")
                return json.loads(text) if text else {}
        except urllib.error.HTTPError as exc:
            raise GitHubError(explain(exc.code, exc.read().decode("utf-8", "replace"))) from exc
        except urllib.error.URLError as exc:
            reason = str(exc.reason)
            hint = ""
            if "CERTIFICATE_VERIFY_FAILED" in reason:
                hint = (
                    " On macOS with Python from python.org, run 'Install Certificates.command' from the Python "
                    "folder in Applications, or run this script inside the project's virtual environment."
                )
            raise GitHubError(f"Could not reach GitHub: {reason}.{hint}") from exc


def explain(status: int, body: str) -> str:
    try:
        message = json.loads(body).get("message", body)
    except ValueError:
        message = body[:200]
    hints = {
        401: "The token was rejected. Check it was copied completely and has not expired.",
        403: "The token lacks permission. Fine-grained: Administration → Read and write on this repository. "
        "Classic: the public_repo (or repo) scope.",
        404: "Repository not found, or the token cannot see it. Check the name and the token's repository access.",
        422: "GitHub refused the values.",
    }
    return f"GitHub returned HTTP {status}: {message}. {hints.get(status, '')}".strip()


# ------------------------------------------------------------------ preview
def preview(current: dict, description: str, topics: list[str]) -> bool:
    """Print what will change. Returns True if anything changes."""
    old_description = current.get("description") or ""
    old_topics = current.get("topics") or []
    added = [t for t in topics if t not in old_topics]
    removed = [t for t in old_topics if t not in topics]
    print("\n📋 What will change on", current.get("html_url", "the repository"))
    print("\n  Description (bio):")
    if old_description == description:
        print("    unchanged:", description)
    else:
        print("    now:", old_description or "(empty)")
        print("    new:", description)
    print(f"\n  Topics ({len(topics)}):")
    if not added and not removed:
        print("    unchanged:", ", ".join(topics))
    else:
        if added:
            print("    + add:   ", ", ".join(added))
        if removed:
            print("    - remove:", ", ".join(removed))
        print("    = final: ", ", ".join(topics))
    return old_description != description or set(old_topics) != set(topics)


def choose_bio(argument: str | None) -> str:
    if argument in BIOS:
        return BIOS[argument]
    if argument:
        return argument.strip()
    print("📝 Choose the bio (About description):")
    for number, (name, text) in enumerate(BIOS.items(), start=1):
        print(f"  {number}) {name}: {text}")
    answer = input("Type 1 or 2 [1]: ").strip() or "1"
    return list(BIOS.values())[int(answer) - 1] if answer in {"1", "2"} else BIOS["short"]


# --------------------------------------------------------------------- main
def run(args, github: GitHub | None = None, ask=input) -> int:
    repo = args.repo or repo_from_git_remote() or DEFAULT_REPO
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise GitHubError(f"'{repo}' is not in owner/name form.")
    topics = validate_topics(list(TOPICS))
    description = choose_bio(args.bio)
    if not description:
        raise GitHubError("The bio is empty.")
    github = github or GitHub(find_token())

    print(f"\n🔎 Reading {repo} ...")
    current = github.call("GET", f"/repos/{repo}")
    changes = preview(current, description, topics)
    if not changes:
        print("\n✅ Already up to date. Nothing to do.")
        return 0
    if args.dry_run:
        print("\n🧪 Dry run: nothing was changed.")
        return 0
    if not args.yes and ask("\nType yes to apply these changes: ").strip().lower() != "yes":
        print("❎ Cancelled. Nothing was changed.")
        return 1

    github.call("PATCH", f"/repos/{repo}", {"description": description})
    github.call("PUT", f"/repos/{repo}/topics", {"names": topics})
    after = github.call("GET", f"/repos/{repo}")
    ok = (after.get("description") or "") == description and set(after.get("topics") or []) == set(topics)
    if ok:
        print(f"\n🎉 Done. Description and {len(topics)} topics are live on {after.get('html_url')}")
        print("   Next: upload docs/images/social-card.png under Settings → Social preview → Edit.")
        return 0
    print("\n⚠️  GitHub accepted the request but the values read back differ. Check the repository page.")
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", help=f"owner/name (default: this folder's origin remote, else {DEFAULT_REPO})")
    parser.add_argument("--bio", help="'short', 'detailed', or your own text in quotes")
    parser.add_argument("--dry-run", action="store_true", help="preview only, change nothing")
    parser.add_argument("--yes", action="store_true", help="apply without asking (for automation)")
    args = parser.parse_args()
    try:
        return run(args)
    except (GitHubError, ValueError) as exc:
        print(f"❌ {exc}")
        return 1
    except KeyboardInterrupt:
        print("\n❎ Cancelled. Nothing was changed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
