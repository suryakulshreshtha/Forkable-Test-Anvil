# 📝 Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- 📸 `scripts/take_screenshots.py` retakes every screenshot in `docs/images` from the real app with demo data. The 7 screens that changed were retaken (sign-in, dashboard light and dark, new plan, approved plan, finished run, phone), and three new ones show *Keep me signed in* with dark mode, the Jira epic and filter field, and a one-case run.

- ▶️ Run one approved case on its own from the plan page or the case editor; "Run again" repeats the same scope.
- 🍪 *keep session* on a run hands cookies and local storage from one case to the next, so a case can start signed in. Off by default.
- 🔑 *Keep me signed in* on the sign-in page (`ANVIL_REMEMBER_ME_DAYS`, default 14); without it the session ends with the browser. The light/dark switch is on the sign-in page too.
- 🔷 The Azure OpenAI provider is labelled *Azure OpenAI (Microsoft Foundry)* and documented as the "Copilot" choice, because GitHub retired GitHub Models on 30 July 2026.
- 🎫 Jira saved-filter links (`...?filter=10001`), and epics bring their child issues.

### Security

- 🐍 The pytest export can no longer run code hidden in case text. A target URL containing `"""`, or a step value, target or description containing a line break, could close the file's docstring or a `# step` comment and run as Python in whoever's CI executed the export. Comments now stay on one line, docstring text is escaped, and target URLs with quotes, spaces, `<>` or backslashes are refused.
- 🧾 Evidence links can no longer climb from your own run's folder into another run's (`run-1/../run-2/...`), which could belong to another workspace.
- ↪️ Forms that return you to the page you came from only follow addresses on this site, so a crafted form cannot redirect a signed-in user elsewhere.
- 🔒 Repeated failed sign-ins pause sign-in for 15 minutes (`ANVIL_LOGIN_MAX_FAILURES`, `ANVIL_LOGIN_LOCKOUT_MINUTES`).
- 🛡️ A Content Security Policy allows scripts only from this server; the two inline scripts became files (`ANVIL_CSP=false` turns it off).
- 🐳 `docker compose` now publishes ports 8000 and 8765 on this computer only (`ANVIL_BIND`, default `127.0.0.1`), because the stack starts with debug pages on.

### Changed

- 📊 Pass rates leave out failures a person confirmed as test, data or environment problems; the dashboard shows them as *Test problem*. The donut's Error colour now follows dark mode.
- ⚙️ CI: every action is pinned to a commit SHA, checkouts no longer keep the token on disk, every job has a time limit, and a new zizmor job fails the build on unpinned actions or other workflow security problems.

## [0.1.0] - 2026-12-19

### Added

- 🗂️ Test plans from pasted text, PDF, Word, Excel, CSV, Markdown and text files, Jira (issue, board, sprint, JQL) and Azure DevOps (work item, saved query, WIQL).
- 🧱 Offline rules generator that reads the live page's accessibility snapshot: page health, 404 handling, console errors, phone layout, slow network, HTTPS, sign-in, one draft per acceptance criterion.
- 🤖 Optional AI generation with OpenAI, Anthropic, Azure OpenAI and Groq; model allow-list and China-origin deny-list; one automatic repair of invalid replies.
- 🧪 Structured step format with 15 actions, 8 target types and 19 checks; 10 quality rules that block untrustworthy cases from approval.
- ▶️ Playwright engine: real assertions, structured locators with strict matching, network throttling, viewport control, host allow-list, blocked-not-failed for missing data and manual steps, failure classification.
- 🧾 Evidence: failure screenshots, Playwright traces (not recorded for secret data by default), optional video, console logs.
- 🐞 Bug filing to Jira and Azure DevOps with failure-describing titles, attachments and fingerprint-based duplicate linking; only confirmed product bugs can be filed.
- 🔄 Push approved cases to Azure DevOps Test Cases (with steps, optional plan/suite) and Jira issues.
- 🐍 Export approved cases as a standalone pytest + Playwright file.
- 📚 Knowledge base with offline or OpenAI embeddings, used in AI prompts.
- 👥 Workspaces, four roles, encrypted secrets, activity log, dashboard with charts, dark mode.
- ⚙️ Database-backed job queue and worker; `scripts/bootstrap.py` and `scripts/dev.py` for one-command setup and start on macOS and Windows.
- 🛠️ Demo shop with 5 switchable planted bugs and a CI quality gate on macOS, Windows and Linux, each with Python 3.12 and 3.13.
- 🔐 Supply-chain allow/deny policy checked in CI, covering the packages installed in the project's environment; packages visible from elsewhere on the machine are listed with their location instead.
- 🐳 One-command Docker setup (`docker compose up`): web app, worker and an optional demo shop, with secrets generated on first run; CI builds the image and checks the app answers.
- 🔎 mypy static type checking, enforced in CI.
- 🪝 pre-commit hooks for ruff lint and format.
- 📊 Test coverage measured and gated in CI at the 70% baseline.
- 🔌 Optional live smoke tests for real Jira, Azure DevOps and AI provider accounts, skipped unless their `ANVIL_LIVE_*` variables are set.
- 🧭 Failing tests and Docker build errors are posted as annotations on the CI run page.
- 🤝 Contributor Covenant code of conduct.
- 📖 Beginner documentation for macOS and Windows.

### Known limitations

- Jira and Azure DevOps clients are tested against a simulated server; confirm with **Test connection** on your own site.
- Xray and Zephyr test management are not supported yet; Jira cases use a normal issue type.
- Knowledge-base search runs in Python, which suits pilot-sized document sets.
- No OCR for scanned PDFs.
