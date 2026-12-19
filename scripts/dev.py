"""Start the web app and the background worker together (and optionally the demo shop).

    python scripts/dev.py           # web app on http://127.0.0.1:8000 + worker
    python scripts/dev.py --demo    # ...plus the demo shop on http://127.0.0.1:8765
    python scripts/dev.py --demo --bugs   # demo shop with its 5 planted bugs

Press Ctrl+C once to stop everything. Works the same on macOS, Linux and Windows.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

if hasattr(sys.stdout, "reconfigure"):  # never crash on emoji in a non-UTF-8 Windows console
    sys.stdout.reconfigure(errors="replace")
COLORS = {"web": "\033[36m", "worker": "\033[35m", "demo": "\033[33m"}
RESET = "\033[0m"


def pump(name: str, process: subprocess.Popen) -> None:
    color = COLORS.get(name, "") if sys.stdout.isatty() else ""
    end = RESET if color else ""
    assert process.stdout is not None, "pump() requires the process to be started with stdout=PIPE"
    for line in iter(process.stdout.readline, ""):
        sys.stdout.write(f"{color}[{name:6}]{end} {line}")
        sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Forkable-Test-Anvil for local development.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo", action="store_true", help="also start the demo shop on port 8765")
    parser.add_argument("--bugs", action="store_true", help="start the demo shop with planted bugs")
    args = parser.parse_args()

    if os.name == "nt":
        os.system("")  # noqa: S605,S607 - switches on colour codes in the Windows console
    if not (ROOT / ".env").exists():
        sys.exit("❌ No .env file yet. Run:  python scripts/bootstrap.py")

    commands = {
        "web": [sys.executable, "manage.py", "runserver", f"127.0.0.1:{args.port}", "--noreload"],
        "worker": [sys.executable, "manage.py", "anvil_worker"],
    }
    if args.demo or args.bugs:
        commands["demo"] = [sys.executable, "-m", "demo_target"] + (["--bugs"] if args.bugs else [])

    processes: dict[str, subprocess.Popen] = {}
    for name, command in commands.items():
        processes[name] = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
        )
        threading.Thread(target=pump, args=(name, processes[name]), daemon=True).start()

    print(f"🚀 Anvil is starting: open http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    if "demo" in processes:
        print("🛠️  Demo shop: http://127.0.0.1:8765  (user demo_user / password demo-pass-123)")
    try:
        while all(p.poll() is None for p in processes.values()):
            time.sleep(0.5)
        stopped = [name for name, p in processes.items() if p.poll() is not None]
        print(f"⚠️  {', '.join(stopped)} stopped unexpectedly - see the messages above.")
    except KeyboardInterrupt:
        print("\n👋 Stopping...")
    finally:
        for process in processes.values():
            if process.poll() is None:
                process.terminate()
        for process in processes.values():
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    main()
