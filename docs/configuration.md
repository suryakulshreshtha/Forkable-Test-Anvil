# ⚙️ Configuration reference

All machine-specific settings live in the **`.env`** file in the project folder. `python scripts/bootstrap.py` creates it from [`.env.example`](../.env.example). Settings that belong to a *workspace* (AI provider, Jira, Azure DevOps, allowed hosts, members) are changed in the app under **⚙️ Settings** instead.

> ✏️ Edit `.env` with any text editor: macOS `open -e .env` · Windows `notepad .env`. Restart the app after a change (`Ctrl + C`, then start again).
>
> 🔐 A variable set in your terminal always wins over the same name in `.env`.

---

## 🧩 Core

| Variable | Default | What it does |
|---|---|---|
| `DJANGO_DEBUG` | `true` in `.env.example` | `true` shows detailed error pages. **Use `false` on any shared server.** |
| `DJANGO_SECRET_KEY` | generated | Signs sessions and forms. Keep secret. Changing it signs everyone out. |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated host names the app answers to, e.g. `anvil.example.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | Needed behind HTTPS on a server, e.g. `https://anvil.example.com` |
| `ANVIL_SESSION_HOURS` | `12` | Longest a sign-in lasts without *Keep me signed in*; it also ends when the browser closes |
| `ANVIL_REMEMBER_ME_DAYS` | `14` | How long a sign-in lasts when *Keep me signed in* is ticked |
| `ANVIL_LOGIN_MAX_FAILURES` | `5` | Failed sign-ins allowed for one username from one address (ten times as many from one address in total) before sign-in pauses. `0` turns the limit off |
| `ANVIL_LOGIN_LOCKOUT_MINUTES` | `15` | How long sign-in pauses after too many failures, and the window failures are counted in |
| `ANVIL_CSP` | `true` | Sends a Content Security Policy that allows scripts only from this server. Set `false` only if a proxy or add-on of yours injects scripts |
| `ANVIL_TIME_ZONE` | `UTC` | Time zone for dates shown in the app, e.g. `Europe/London`, `Asia/Kolkata`, `America/New_York` |
| `ANVIL_LOG_LEVEL` | `INFO` | `DEBUG` for more detail while troubleshooting |

## 🔐 Secrets

| Variable | Default | What it does |
|---|---|---|
| `ANVIL_VAULT_KEY` | generated | Encrypts API keys, tokens and secret test data in the database. **Back it up.** If it is lost or changed, stored secrets cannot be read and must be entered again. |

Print a fresh key (does not change anything): `python scripts/bootstrap.py --print-vault-key`.

## 🗄️ Database and files

| Variable | Default | What it does |
|---|---|---|
| `DATABASE_URL` | `sqlite:///var/anvil.sqlite3` | Where data is stored. See below for PostgreSQL. |
| `ANVIL_DATA_DIR` | `var` | Folder for the SQLite file, screenshots, traces and videos |
| `ANVIL_MAX_UPLOAD_MB` | `15` | Largest requirement file you can upload |

### 🐘 Using PostgreSQL (for teams)

SQLite is perfect for one person. For a shared server use PostgreSQL:

| # | Step | Command / value |
|---|---|---|
| 1 | Install the driver | `pip install -r requirements-postgres.txt` |
| 2 | Create a database and user (ask your DBA, or in `psql`) | `CREATE USER anvil WITH PASSWORD 'choose-one';` then `CREATE DATABASE anvil OWNER anvil;` |
| 3 | Point the app at it in `.env` | `DATABASE_URL=postgres://anvil:choose-one@localhost:5432/anvil` |
| 4 | Create the tables | `python manage.py migrate` |
| 5 | Create the first workspace and admin | `python manage.py anvil_setup` |

> Special characters in the password must be URL-encoded inside `DATABASE_URL` (for example `@` becomes `%40`).
> Add `?sslmode=require` at the end for managed cloud databases.

## 🌐 Browser

| Variable | Default | What it does |
|---|---|---|
| `ANVIL_BROWSER_CHANNEL` | empty | Empty = Playwright's own Chromium (`python -m playwright install chromium`). `chrome` = your installed Google Chrome. `msedge` = your installed Microsoft Edge. |
| `ANVIL_HEADLESS` | `true` | `false` opens a visible browser window during runs — great for learning and debugging. You can also tick **show browser** next to the Run button. |
| `ANVIL_ACTION_TIMEOUT_MS` | `10000` | Longest wait for an element before a click or fill fails |
| `ANVIL_ASSERT_TIMEOUT_MS` | `5000` | Longest wait for a check (for example "heading is visible") |
| `ANVIL_NAVIGATION_TIMEOUT_MS` | `30000` | Longest wait for a page to load |

## 🧾 Evidence

| Variable | Default | What it does |
|---|---|---|
| `ANVIL_TRACE_ON_FAILURE` | `true` | Keep a Playwright trace (a replayable recording) for each failed case |
| `ANVIL_TRACE_WITH_SECRETS` | `false` | Traces record what was typed. With `false`, cases that use **secret** test data are not traced, so passwords never land in a trace file. |
| `ANVIL_VIDEO_ON_FAILURE` | `false` | Also keep a video of failed cases |

Open a trace with `python -m playwright show-trace trace.zip`.

## ⏱️ Worker and limits

| Variable | Default | What it does |
|---|---|---|
| `ANVIL_WORKER_POLL_SECONDS` | `2` | How often an idle worker checks for new jobs |
| `ANVIL_WORKER_STALE_MINUTES` | `30` | A job whose worker vanished for this long is retried or marked failed |
| `ANVIL_MAX_CASES_PER_PLAN` | `60` | Upper limit on generated cases per plan |
| `ANVIL_AI_TIMEOUT_SECONDS` | `120` | Longest wait for an AI provider reply |
| `ANVIL_HTTP_TIMEOUT_SECONDS` | `30` | Longest wait for Jira / Azure DevOps |

## 🏭 Production-only switches (when `DJANGO_DEBUG=false`)

| Variable | Default | What it does |
|---|---|---|
| `ANVIL_SECURE_COOKIES` | `true` | Cookies only over HTTPS |
| `ANVIL_SSL_REDIRECT` | `false` | Redirect HTTP to HTTPS inside the app (usually your proxy does this) |
| `ANVIL_HSTS_SECONDS` | `0` | Turn on HSTS once HTTPS works everywhere, e.g. `31536000` |

See [deployment](deployment.md) for the full checklist.

## 🏢 Workspace settings (in the app)

| Section | Settings | Who can change |
|---|---|---|
| 🤖 AI provider | provider, model ID, Azure endpoint/deployment/API version, embeddings, API keys | Workspace admin |
| 🎯 Jira | site URL (only the site; a pasted board URL is trimmed for you), email, project key, issue types, API token | Workspace admin |
| 🔷 Azure DevOps | organization URL, project, test plan ID, test suite ID, PAT | Workspace admin |
| 🛡️ Execution safety | extra allowed target hosts (one per line) | Workspace admin |
| 👥 Members | add a user by username and pick a role | Workspace admin |

API keys and tokens are encrypted with `ANVIL_VAULT_KEY` and only the last four characters are ever shown again.
