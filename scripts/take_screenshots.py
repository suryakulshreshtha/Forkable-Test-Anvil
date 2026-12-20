"""Retake the screenshots in docs/images from the real app, with demo data only.

    python scripts/take_screenshots.py               # writes docs/images/*.png
    python scripts/take_screenshots.py --out /tmp/x  # somewhere else, to compare first

It starts its own throwaway copy of everything in a temporary folder: a fresh SQLite
database, the web app, the worker and the demo shop with its planted bugs on port
8765 (so the target URL in the pictures reads http://127.0.0.1:8765). Then it walks
the user guide in Chromium: sign in, create the demo plan, review, answer the
clarification, add test data, run, triage and file nothing. No real account, key,
token or site is used; the Jira example uses the docs' placeholder site.

Needs Playwright's Chromium (``python -m playwright install chromium``) and the
demo shop's port 8765 free. Banner and social card are artwork and are not touched.
"""

from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_URL = "http://127.0.0.1:8765"
WIDTH, HEIGHT = 1366, 860
ADMIN_PASSWORD = "demo-admin-pass-123"  # throwaway account in a temporary database

REQUIREMENTS = """As a shopper I want to sign in so that I can see the products.

Acceptance criteria:
- A signed-in shopper sees the product list
- A wrong password shows a clear error message"""

# The answer to the sign-in case's clarification question, from docs/user-guide.md.
SIGN_IN_STEPS = """[
  {"action": "goto", "url": "/login"},
  {"action": "fill", "target": {"by": "label", "value": "Username"}, "value": "{{data.username}}"},
  {"action": "fill", "target": {"by": "label", "value": "Password"}, "value": "{{data.password}}"},
  {"action": "click", "target": {"by": "role", "role": "button", "name": "Sign in"}},
  {"action": "assert", "check": "url_contains", "expected": "/products"},
  {"action": "assert", "check": "visible",
   "target": {"by": "role", "role": "heading", "name": "Products", "exact": true}}
]"""

TEST_DATA = (
    ("username", "demo_user", False),
    ("password", "demo-pass-123", True),
    ("wrong_password", "not-the-password", False),
)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for(url: str, seconds: float = 30) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):  # noqa: S310 - our own local server
                return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError(f"{url} did not answer within {seconds} seconds")


@contextmanager
def running_stack(data_dir: Path, port: int) -> Iterator[str]:
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "true",
        "DJANGO_SECRET_KEY": "screenshots-only-secret-key-0123456789-abcdefghij",
        "ANVIL_VAULT_KEY": "q2n1Yt0Jq0m9bXk3cVq3cF7mY0b6dW8rY1s2t3u4v5w=",
        "ANVIL_DATA_DIR": str(data_dir),
        # Own database in the temporary folder, never the one in var/ that a real install uses.
        "DATABASE_URL": f"sqlite:///{(data_dir / 'anvil.sqlite3').as_posix()}",
        "ANVIL_ADMIN_PASSWORD": ADMIN_PASSWORD,
        "PYTHONUNBUFFERED": "1",
    }
    manage = [sys.executable, str(ROOT / "manage.py")]
    subprocess.run([*manage, "migrate", "-v0"], env=env, check=True, cwd=ROOT)
    subprocess.run([*manage, "anvil_setup", "--no-input", "--username", "admin"], env=env, check=True, cwd=ROOT)
    logs = data_dir / "logs"
    logs.mkdir()
    commands = {
        "web": [*manage, "runserver", f"127.0.0.1:{port}", "--noreload"],
        "worker": [*manage, "anvil_worker"],
        "demo": [sys.executable, "-m", "demo_target", "--bugs"],
    }
    processes = []
    try:
        for name, command in commands.items():
            log = (logs / f"{name}.log").open("w", encoding="utf-8")
            processes.append(subprocess.Popen(command, env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT))
        base = f"http://127.0.0.1:{port}"
        wait_for(base + "/login/")
        wait_for(DEMO_URL + "/")
        yield base
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def shoot(page, path: Path, *, full: bool = True, max_height: int | None = None) -> None:
    """Screenshot at 1366 px wide. A full page is shot with a window as tall as the page,
    so the sticky sidebar and the 100vh areas reach the bottom instead of stopping."""
    page.wait_for_load_state("networkidle")
    page.evaluate("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
    if full:
        height = int(page.evaluate("Math.ceil(document.documentElement.scrollHeight)"))
        if max_height:
            height = min(height, max_height)
        page.set_viewport_size({"width": WIDTH, "height": max(height, HEIGHT)})
        page.wait_for_timeout(400)
    page.screenshot(path=str(path))
    page.set_viewport_size({"width": WIDTH, "height": HEIGHT})
    print("  saved", path.name)


def take(base: str, out: Path) -> None:
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page = context.new_page()
        page.on("dialog", lambda dialog: dialog.accept())

        # 1. Sign in, light and dark
        page.goto(base + "/login/")
        shoot(page, out / "login.png", full=False)
        page.get_by_role("button", name="Switch light or dark mode").click()
        shoot(page, out / "login-dark.png", full=False)
        page.get_by_role("button", name="Switch light or dark mode").click()
        page.get_by_label("Username").fill("admin")
        page.get_by_label("Password").fill(ADMIN_PASSWORD)
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_url(base + "/", timeout=10_000)

        # 2. New plan, and the Jira field with an epic and a saved filter
        page.goto(base + "/plans/new/")
        page.get_by_label("Title").fill("Demo shop - smoke and sign-in")
        page.get_by_label("Target URL").fill(DEMO_URL)
        page.get_by_label(re.compile("Requirements")).fill(REQUIREMENTS)
        page.get_by_label("Instructions").fill("Focus on sign-in and basic page health.")
        jira = page.get_by_label(re.compile("^Jira issues"))
        jira.fill("KAN-5\nhttps://your-team.atlassian.net/issues/?filter=10001")
        page.set_viewport_size({"width": WIDTH, "height": int(page.evaluate("document.documentElement.scrollHeight"))})
        page.evaluate("window.scrollTo(0, 0); document.activeElement.blur()")
        top = page.locator(".field", has=jira).bounding_box()
        bottom = page.locator(".field", has=page.get_by_label(re.compile("^Azure DevOps"))).bounding_box()
        card = page.locator("form.card").bounding_box()
        assert top and bottom and card
        page.screenshot(
            path=str(out / "new-plan-jira.png"),
            clip={
                "x": card["x"],
                "y": top["y"] - 16,
                "width": card["width"],
                "height": bottom["y"] + bottom["height"] - top["y"] + 24,
            },
        )
        page.set_viewport_size({"width": WIDTH, "height": HEIGHT})
        print("  saved new-plan-jira.png")
        jira.fill("")  # Jira is not set up in this throwaway copy
        shoot(page, out / "new-plan.png")
        page.get_by_role("button", name=re.compile("Create plan")).click()
        page.wait_for_url(re.compile(r"/plans/\d+/$"))
        plan_url = page.url
        page.get_by_role("button", name=re.compile(r"Approve \d+ lint-clean drafts")).wait_for(timeout=120_000)
        shoot(page, out / "plan-generated.png")

        # 3. The sign-in case asks what a signed-in user sees
        page.get_by_role("link", name="Sign in with valid credentials").click()
        shoot(page, out / "case-editor.png")
        page.goto(plan_url)
        page.get_by_role("button", name=re.compile(r"Approve \d+ lint-clean drafts")).click()
        page.wait_for_load_state()
        page.get_by_role("link", name="Sign in with valid credentials").click()
        page.get_by_label("Steps").fill(SIGN_IN_STEPS)
        page.get_by_role("button", name="Save and approve").click()
        page.wait_for_load_state()

        # 4. Test data, then the approved plan with its Run buttons and keep session
        page.goto(plan_url)
        for key, value, secret in TEST_DATA:
            row = page.locator("tr", has=page.locator(f"code:text-is('{key}')"))
            row.get_by_label(f"Value for {key}").fill(value)
            if secret:
                row.get_by_label("secret").check()
            row.get_by_role("button", name="Save").click()
            page.wait_for_load_state()
        page.goto(plan_url)  # without the last "Saved" message
        shoot(page, out / "plan-approved.png")

        # 5. Run on the shop with its planted bugs
        page.get_by_role("button", name=re.compile(r"Run \d+ approved")).click()
        page.wait_for_url(re.compile(r"/runs/\d+/$"))
        expect(page.get_by_text("Finished").first).to_be_visible(timeout=180_000)
        shoot(page, out / "run-finished.png")

        # 6. One failure, before its cause is confirmed; then confirm it
        page.get_by_role("link", name="Sign in with valid credentials").click()
        shoot(page, out / "result-detail.png")
        page.get_by_label("What is it really?").select_option(label="Product bug")
        page.get_by_role("button", name="Confirm cause").click()
        page.wait_for_load_state()
        page.goto(base + "/bugs/")
        shoot(page, out / "bugs.png")

        # 7. Dashboard, light and dark
        page.goto(base + "/")
        page.wait_for_function("window.Chart && Chart.getChart('resultsChart') && Chart.getChart('monthlyChart')")
        page.wait_for_timeout(800)  # chart animation
        shoot(page, out / "dashboard.png")
        page.get_by_role("button", name="Switch light or dark mode").click()
        page.wait_for_timeout(300)
        page.reload()
        page.wait_for_function("window.Chart && Chart.getChart('resultsChart')")
        page.wait_for_timeout(800)
        shoot(page, out / "dashboard-dark.png", full=False)
        page.get_by_role("button", name="Switch light or dark mode").click()

        # 8. One approved case on its own
        page.goto(plan_url)
        page.get_by_role("button", name="Run TC-006 on its own").click()
        page.wait_for_url(re.compile(r"/runs/\d+/$"))
        expect(page.get_by_text("Finished").first).to_be_visible(timeout=120_000)
        shoot(page, out / "run-single-case.png")

        # 9. Phone (dark), knowledge base, settings refusing a denied model
        phone = browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=1, storage_state=context.storage_state()
        )
        phone_page = phone.new_page()
        phone_page.add_init_script("localStorage.setItem('anvil-theme', 'dark')")
        phone_page.goto(plan_url)
        phone_page.wait_for_load_state("networkidle")
        phone_page.screenshot(path=str(out / "mobile.png"))
        print("  saved mobile.png")
        phone.close()
        page.goto(base + "/knowledge/")
        shoot(page, out / "knowledge.png", full=False)
        page.goto(base + "/settings/")
        page.get_by_label("AI provider").select_option(label="Groq (approved models only)")
        page.get_by_label("Model ID").fill("qwen/qwen3-32b")
        page.get_by_role("button", name="Save AI settings").click()
        page.wait_for_load_state()
        shoot(page, out / "settings-policy.png", max_height=2400)
        browser.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "images")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="anvil-shots-") as tmp, running_stack(Path(tmp), free_port()) as base:
        print(f"App at {base}, demo shop at {DEMO_URL} (planted bugs on). Saving to {args.out}")
        take(base, args.out)


if __name__ == "__main__":
    main()
