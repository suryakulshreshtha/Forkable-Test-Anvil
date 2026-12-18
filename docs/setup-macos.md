# 🍎 Setup on macOS — step by step

This guide assumes you have never set up a Python project before. Every command is in a table; copy it exactly. Allow about **15 minutes** the first time.

> 🧭 **Terminal basics.** Open **Terminal** with `⌘ Cmd + Space`, type `Terminal`, press `Return`. You type a command after the `%` or `$` sign and press `Return`. Lines starting with `#` in this guide are comments — do not type them.

---

## 1️⃣ Check what you already have

| Check | Command | Good answer |
|---|---|---|
| Python version | `python3 --version` | `Python 3.12.x` or `3.13.x` (or newer) |
| Git (optional) | `git --version` | `git version 2.x` |

- **Python missing or older than 3.12?** → step 2.
- **Git missing?** macOS offers to install the *Command Line Tools* when you run `git --version`. Click **Install**. Or run `xcode-select --install`. You only need Git if you want to clone or commit; the zip download works without it.

## 2️⃣ Install Python (only if needed)

Pick **one** way:

| Option | How | When to choose it |
|---|---|---|
| 🅰️ Official installer (simplest) | Download the latest **macOS installer** from <https://www.python.org/downloads/>, open the `.pkg`, click through | You are new to this |
| 🅱️ Homebrew | `brew install python@3.13` | You already use Homebrew |

Close Terminal, open it again, and re-run `python3 --version`.

## 3️⃣ Get the code

| Option | Steps |
|---|---|
| 📦 Zip file | Double-click `Forkable-Test-Anvil.zip` in **Downloads**. Move the `Forkable-Test-Anvil` folder to a place you like, for example your home folder. |
| 🌿 Git | `git clone <your-repository-url> Forkable-Test-Anvil` |

Now move Terminal **into** the folder:

| What | Command |
|---|---|
| Go into the folder (zip in Downloads example) | `cd ~/Downloads/Forkable-Test-Anvil` |
| Tip: type `cd ` then drag the folder from Finder into Terminal | `cd ` + drag + `Return` |
| Check you are in the right place (you should see `manage.py`) | `ls` |

## 4️⃣ Create and turn on a virtual environment

A *virtual environment* is a private box for this project's Python packages, so they do not mix with anything else on your Mac.

| # | What | Command |
|---|---|---|
| 1 | Create it (once) | `python3 -m venv .venv` |
| 2 | Turn it on (every new Terminal window) | `source .venv/bin/activate` |
| 3 | Check: the prompt now starts with `(.venv)` | — |
| 4 | Check: `python` now means the project's Python | `python --version` |
| 5 | Update the installer | `python -m pip install --upgrade pip` |

> 🔁 **Every time** you open a new Terminal window for this project: `cd` into the folder, then `source .venv/bin/activate`.
> To turn it off: `deactivate`.

## 5️⃣ Install the app

| What | Command | Notes |
|---|---|---|
| Install packages | `pip install -r requirements.txt` | Takes 1–2 minutes |
| *(Optional)* developer tools: tests and linter | `pip install -r requirements-dev.txt` | Needed to run `pytest` |
| *(Optional)* PostgreSQL driver | `pip install -r requirements-postgres.txt` | Only for a team server; see [configuration](configuration.md) |

## 6️⃣ One-time setup

```bash
python scripts/bootstrap.py
```

It does four things and tells you about each one:

| Step | Result |
|---|---|
| 🔑 Creates `.env` | Your private settings file with two new random keys. **Never share it or commit it.** |
| 🗄️ Builds the database | `var/anvil.sqlite3` |
| 👤 Creates the first workspace and an admin account | It asks for a username, email (optional) and password. The password is hidden while you type — that is normal. Use at least 10 characters. |
| 🌐 Downloads Playwright's Chromium | A one-time download; skip it with `--skip-browser` |

> 🧩 Prefer your installed Google Chrome over the download? Run `python scripts/bootstrap.py --skip-browser`, then set `ANVIL_BROWSER_CHANNEL=chrome` in `.env`.

## 7️⃣ Start everything

```bash
python scripts/dev.py --demo
```

| You will see | Meaning |
|---|---|
| `[web   ] Starting ... server at http://127.0.0.1:8000/` | The app is running |
| `[worker] Anvil worker ... started` | Background jobs (generation, runs) will be processed |
| `[demo  ] Anvil demo shop (healthy) on http://127.0.0.1:8765` | The practice website |

Open **<http://127.0.0.1:8000>** in Safari, Chrome or Firefox and sign in with the admin account from step 6.

| Want to… | Command |
|---|---|
| Stop everything | `Ctrl + C` in the Terminal window |
| Start without the demo shop | `python scripts/dev.py` |
| Start the demo shop **with its 5 planted bugs** | `python scripts/dev.py --demo --bugs` |
| Use a different port for the app | `python scripts/dev.py --port 8001` |

### Prefer separate windows? (same result)

| Terminal window | Commands |
|---|---|
| 1 — web app | `source .venv/bin/activate` then `python manage.py runserver` |
| 2 — worker | `source .venv/bin/activate` then `python manage.py anvil_worker` |
| 3 — demo shop | `source .venv/bin/activate` then `python -m demo_target` (add `--bugs` for planted bugs) |

## 8️⃣ Next steps

- 🧭 Follow the [user guide](user-guide.md) for your first plan and run.
- ⚙️ Connect Jira, Azure DevOps or an AI provider: [integrations](integrations.md), [AI providers](ai-providers.md).
- 🧪 Run the project's own tests: `pip install -r requirements-dev.txt` then `python -m pytest`.

## 📋 Daily cheat sheet

| Task | Command |
|---|---|
| Open the project | `cd ~/path/to/Forkable-Test-Anvil` |
| Turn on the environment | `source .venv/bin/activate` |
| Start | `python scripts/dev.py --demo` |
| Stop | `Ctrl + C` |
| Update packages after pulling new code | `pip install -r requirements.txt` |
| Apply database changes after pulling new code | `python manage.py migrate` |
| Create another user | `python manage.py createsuperuser` (admin) or use <http://127.0.0.1:8000/admin/> |
| Open a Playwright trace | `python -m playwright show-trace path/to/trace.zip` |

Something went wrong? → [troubleshooting](troubleshooting.md#-macos).
