# 🪟 Setup on Windows — step by step

This guide assumes you have never set up a Python project before. Commands are shown for **PowerShell** (recommended) and the older **Command Prompt (CMD)**. Allow about **15 minutes** the first time. Works on Windows 10 and 11.

> 🧭 **Terminal basics.** Press `⊞ Win`, type `PowerShell`, press `Enter`. (Windows Terminal works too.) You type a command after the `>` sign and press `Enter`. Lines starting with `#` are comments — do not type them.

---

## 1️⃣ Check what you already have

| Check | PowerShell / CMD | Good answer |
|---|---|---|
| Python launcher | `py --version` | `Python 3.12.x` or `3.13.x` (or newer) |
| Installed Pythons | `py --list` | a line with `3.12` or newer |
| Git (optional) | `git --version` | `git version 2.x` |

- **`py` not found, or older than 3.12?** → step 2.
- **Message "Python was not found; run without arguments to install from the Microsoft Store"?** That is a Windows shortcut, not real Python. Install Python as in step 2, then turn the shortcut off: **Settings → Apps → Advanced app settings → App execution aliases →** switch off `python.exe` and `python3.exe`.

## 2️⃣ Install Python (only if needed)

1. Download the latest **Windows installer (64-bit)** from <https://www.python.org/downloads/>.
2. Run it. On the first screen tick ✅ **"Add python.exe to PATH"**. Keep ✅ **"Use admin privileges when installing py.exe"** if offered.
3. Click **Install Now**. At the end, if you see **"Disable path length limit"**, click it.
4. Close PowerShell, open a new one, run `py --version`.

**Git (optional):** install from <https://git-scm.com/downloads>, accepting the defaults. You only need it to clone or commit; the zip works without it.

## 3️⃣ Get the code

| Option | Steps |
|---|---|
| 📦 Zip file | Right-click `Forkable-Test-Anvil.zip` → **Extract All…** → choose a short path such as `C:\dev`. Short paths avoid Windows path-length problems. |
| 🌿 Git | `git clone <your-repository-url> C:\dev\Forkable-Test-Anvil` |

Move the terminal **into** the folder:

| What | PowerShell | CMD |
|---|---|---|
| Go into the folder | `cd C:\dev\Forkable-Test-Anvil` | `cd /d C:\dev\Forkable-Test-Anvil` |
| Check you are in the right place (you should see `manage.py`) | `dir` | `dir` |

> 💡 In File Explorer, open the folder, click the address bar, type `powershell`, press `Enter` — PowerShell opens already in that folder.

## 4️⃣ Create and turn on a virtual environment

A *virtual environment* is a private box for this project's Python packages.

| # | What | PowerShell | CMD |
|---|---|---|---|
| 1 | Create it (once) | `py -3 -m venv .venv` | `py -3 -m venv .venv` |
| 2 | Turn it on (every new window) | `.\.venv\Scripts\Activate.ps1` | `.venv\Scripts\activate.bat` |
| 3 | Check: the prompt now starts with `(.venv)` | — | — |
| 4 | Check the project's Python | `python --version` | `python --version` |
| 5 | Update the installer | `python -m pip install --upgrade pip` | `python -m pip install --upgrade pip` |

> ⚠️ **PowerShell says "running scripts is disabled on this system"?** Run this once, type `Y`, press `Enter`, then repeat row 2:
>
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```
>
> It only changes the setting for your user. Or use CMD instead.

> 🔁 **Every time** you open a new window: `cd` into the folder, then turn the environment on (row 2). To turn it off: `deactivate`.

## 5️⃣ Install the app

| What | Command (PowerShell and CMD) | Notes |
|---|---|---|
| Install packages | `pip install -r requirements.txt` | 1–2 minutes |
| *(Optional)* developer tools: tests and linter | `pip install -r requirements-dev.txt` | Needed to run `pytest` |
| *(Optional)* PostgreSQL driver | `pip install -r requirements-postgres.txt` | Only for a team server |

## 6️⃣ One-time setup

```powershell
python scripts\bootstrap.py
```

| Step | Result |
|---|---|
| 🔑 Creates `.env` | Your private settings file with two new random keys. **Never share it or commit it.** |
| 🗄️ Builds the database | `var\anvil.sqlite3` |
| 👤 Creates the first workspace and an admin account | It asks for a username, email (optional) and password. The password is hidden while you type — that is normal. Use at least 10 characters. |
| 🌐 Downloads Playwright's Chromium | A one-time download; skip it with `--skip-browser` |

> 🧩 Prefer your installed Microsoft Edge or Google Chrome? Run `python scripts\bootstrap.py --skip-browser`, then set `ANVIL_BROWSER_CHANNEL=msedge` (or `chrome`) in `.env` with Notepad: `notepad .env`.

## 7️⃣ Start everything

```powershell
python scripts\dev.py --demo
```

| You will see | Meaning |
|---|---|
| `[web   ] Starting ... server at http://127.0.0.1:8000/` | The app is running |
| `[worker] Anvil worker ... started` | Background jobs will be processed |
| `[demo  ] Anvil demo shop (healthy) on http://127.0.0.1:8765` | The practice website |

Open **<http://127.0.0.1:8000>** in Edge, Chrome or Firefox and sign in with your admin account.

> 🛡️ **Windows Defender Firewall** may ask whether Python can use the network. The app only listens on `127.0.0.1` (your own computer), so **Private networks** is enough — or cancel; local use still works.

| Want to… | Command |
|---|---|
| Stop everything | `Ctrl + C` |
| Start without the demo shop | `python scripts\dev.py` |
| Start the demo shop **with its 5 planted bugs** | `python scripts\dev.py --demo --bugs` |
| Use another port | `python scripts\dev.py --port 8001` |

### Prefer separate windows? (same result)

| Window | PowerShell commands |
|---|---|
| 1 — web app | `.\.venv\Scripts\Activate.ps1` then `python manage.py runserver` |
| 2 — worker | `.\.venv\Scripts\Activate.ps1` then `python manage.py anvil_worker` |
| 3 — demo shop | `.\.venv\Scripts\Activate.ps1` then `python -m demo_target` (add `--bugs` for planted bugs) |

## 8️⃣ Setting environment variables for one command

Some guides (such as running an exported pytest file) set a variable for the current window:

| Goal | PowerShell | CMD |
|---|---|---|
| Set a variable | `$env:ANVIL_BASE_URL = "http://127.0.0.1:8765"` | `set ANVIL_BASE_URL=http://127.0.0.1:8765` |
| Show it | `echo $env:ANVIL_BASE_URL` | `echo %ANVIL_BASE_URL%` |
| Remove it | `Remove-Item Env:ANVIL_BASE_URL` | `set ANVIL_BASE_URL=` |

## 📋 Daily cheat sheet

| Task | PowerShell | CMD |
|---|---|---|
| Open the project | `cd C:\dev\Forkable-Test-Anvil` | `cd /d C:\dev\Forkable-Test-Anvil` |
| Turn on the environment | `.\.venv\Scripts\Activate.ps1` | `.venv\Scripts\activate.bat` |
| Start | `python scripts\dev.py --demo` | `python scripts\dev.py --demo` |
| Stop | `Ctrl + C` | `Ctrl + C` |
| Update packages after pulling new code | `pip install -r requirements.txt` | same |
| Apply database changes after pulling new code | `python manage.py migrate` | same |
| Open a Playwright trace | `python -m playwright show-trace path\to\trace.zip` | same |

Something went wrong? → [troubleshooting](troubleshooting.md#-windows).
