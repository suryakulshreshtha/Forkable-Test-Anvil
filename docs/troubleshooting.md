# 🆘 Troubleshooting

Find the message you see, then apply the fix. Most problems are one of the first five rows.

## 🌍 Both systems

| You see | Why | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'django'` | The virtual environment is off | Turn it on (macOS `source .venv/bin/activate`, Windows `.\.venv\Scripts\Activate.ps1`) and try again |
| `DJANGO_SECRET_KEY is not set` / `ANVIL_VAULT_KEY is not set` | No `.env` file yet | `python scripts/bootstrap.py` |
| Top bar shows ⚠️ **Worker not running**; plans stay on *Generating* and runs stay *Queued* | The background worker is not started | Use `python scripts/dev.py`, or run `python manage.py anvil_worker` in a second terminal |
| `Executable doesn't exist at …/ms-playwright/…` | Playwright's Chromium is not downloaded | `python -m playwright install chromium`, or set `ANVIL_BROWSER_CHANNEL=chrome` (or `msedge`) in `.env` |
| `Error: That port is already in use` / `Address already in use` | Something already uses port 8000 or 8765 | Stop the other program (see your system below) or start on another port: `python scripts/dev.py --port 8001` |
| Generation failed: *No OpenAI API key saved* | AI provider chosen but no key | Settings → 🤖 AI provider → paste the key, or switch back to *Built-in rules* |
| Settings: *… is blocked by the supply-chain policy* | The model comes from a denied family | Pick an approved model; see [AI providers](ai-providers.md) |
| Case is ⛔ **Blocked: Missing test data: password** | The plan has no value for that key | Plan page → 🔑 Test data → set it |
| ⛔ **Blocked: … is not an allowed target host** | A step opens a different site | Settings → 🛡️ Execution safety → add the host (one per line) |
| ❌ *More than one element matches …* | The target is ambiguous | Make it specific: add `name`, `"exact": true`, or `"nth": 0` if several are expected |
| ❌ *Could not find the … within the time limit* | The element is missing, renamed, or appears late | Open the screenshot/trace; fix the target or raise `ANVIL_ACTION_TIMEOUT_MS` |
| ⚠️ Error: `net::ERR_CONNECTION_REFUSED` | The target site is not running | Start it (for the demo: `python -m demo_target`) |
| *A stored secret could not be decrypted* | `ANVIL_VAULT_KEY` changed | Restore the old key in `.env`, or re-enter the keys in Settings |
| Forgot the admin password | — | `python manage.py changepassword admin` |
| `django.db.utils.OperationalError: no such table` | New code, old database | `python manage.py migrate` |
| Pages look unstyled | Browser cache or a proxy blocking `/static/` | Hard refresh (`⌘ Shift R` / `Ctrl F5`); with `DJANGO_DEBUG=false` see [deployment](deployment.md) |

## 🍎 macOS

| You see | Fix |
|---|---|
| `zsh: command not found: python` | Use `python3` until the virtual environment is on; inside it `python` works |
| `xcrun: error: invalid active developer path` when using git | `xcode-select --install` |
| Which program uses port 8000? | `lsof -i :8000` then `kill <PID>` |
| `Permission denied` running a script | Always start scripts with `python …`, e.g. `python scripts/dev.py` |
| Chromium is blocked by Gatekeeper | Re-run `python -m playwright install chromium`, or use `ANVIL_BROWSER_CHANNEL=chrome` with Google Chrome installed |

## 🪟 Windows

| You see | Fix |
|---|---|
| `running scripts is disabled on this system` (PowerShell) | `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, answer `Y`; or use CMD with `.venv\Scripts\activate.bat` |
| `Python was not found; run without arguments to install from the Microsoft Store` | Install Python from python.org, then Settings → Apps → Advanced app settings → App execution aliases → turn off `python.exe` and `python3.exe` |
| `'py' is not recognized` | Re-run the Python installer and choose *Modify* → tick *py launcher*; or use `python` |
| Which program uses port 8000? | `netstat -ano \| findstr :8000` then `taskkill /PID <PID> /F` |
| Path too long errors while installing | Extract to a short folder such as `C:\dev`; or enable long paths in the Python installer (*Disable path length limit*) |
| Emoji show as boxes or `?` in the console | Cosmetic only. Windows Terminal shows them correctly. |
| Firewall prompt when starting | The app listens only on `127.0.0.1`; allowing *Private networks* is enough |
| Antivirus quarantines Chromium | Allow `%USERPROFILE%\AppData\Local\ms-playwright`, or use `ANVIL_BROWSER_CHANNEL=msedge` |

## 🔍 Getting more detail

| Need | How |
|---|---|
| More logging | Set `ANVIL_LOG_LEVEL=DEBUG` in `.env` and restart |
| Watch the browser | Tick **show browser** next to Run, or `ANVIL_HEADLESS=false` |
| Replay a failure step by step | Result page → 🎞️ trace → `python -m playwright show-trace trace.zip` |
| See background job errors | `/admin/` → Jobs → open the failed job (the error is stored) |

Still stuck? Open an issue using the 🐞 bug report template and paste the terminal output (remove keys and passwords first).
