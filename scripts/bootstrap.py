"""One-time setup: create .env with fresh secret keys, build the database, create an admin.

Run from the project folder with the virtual environment active:

    python scripts/bootstrap.py

Safe to run again: an existing .env is never overwritten.
Use ``--print-vault-key`` to print a new vault key without changing anything.
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

if hasattr(sys.stdout, "reconfigure"):  # never crash on emoji in a non-UTF-8 Windows console
    sys.stdout.reconfigure(errors="replace")
ENV_FILE = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"


def new_vault_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")


def new_secret_key() -> str:
    return secrets.token_urlsafe(50)


def write_env() -> bool:
    if ENV_FILE.exists():
        print("✅ .env already exists - keeping it.")
        return False
    text = EXAMPLE.read_text(encoding="utf-8")
    text = text.replace("DJANGO_SECRET_KEY=change-me", f"DJANGO_SECRET_KEY={new_secret_key()}")
    text = text.replace("ANVIL_VAULT_KEY=change-me", f"ANVIL_VAULT_KEY={new_vault_key()}")
    ENV_FILE.write_text(text, encoding="utf-8")
    print("✅ Created .env with new secret keys. Keep this file private - it is in .gitignore.")
    return True


def run(*args: str) -> None:
    print("▶", " ".join(args))
    result = subprocess.run([sys.executable, *args], cwd=ROOT)
    if result.returncode != 0:
        sys.exit(f"❌ Step failed: {' '.join(args)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--print-vault-key", action="store_true", help="print a new ANVIL_VAULT_KEY and exit")
    parser.add_argument("--skip-browser", action="store_true", help="do not download Playwright's Chromium")
    args = parser.parse_args()
    if args.print_vault_key:
        print(new_vault_key())
        return
    if sys.version_info < (3, 12):  # noqa: UP036 - friendly message on old Pythons
        sys.exit("❌ Python 3.12 or newer is needed. See docs/setup-macos.md or docs/setup-windows.md.")
    if sys.prefix == sys.base_prefix:
        print("⚠️  No virtual environment is active. It is safer to create one first (see the setup guide).")

    write_env()
    run("manage.py", "migrate", "--no-input")
    run("manage.py", "anvil_setup")
    if not args.skip_browser:
        run("-m", "playwright", "install", "chromium")
    print("\n🎉 All set. Start everything with:  python scripts/dev.py --demo")
    print("   Then open http://127.0.0.1:8000 and sign in with the admin account you just created.")


if __name__ == "__main__":
    main()
