<p align="center">
  <img src="docs/images/banner.png" alt="Forkable-Test-Anvil: plan, generate, review, run and track web tests" width="100%">
</p>

<p align="center">
  <a href="https://github.com/suryakulshreshtha/Forkable-Test-Anvil/actions/workflows/ci.yml"><img src="https://github.com/suryakulshreshtha/Forkable-Test-Anvil/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="docs/testing.md#-coverage"><img src="https://img.shields.io/badge/coverage-73%25-yellow" alt="Test coverage: 73%"></a>
</p>

> The coverage badge is a static image, not a live number from CI — it is the measurement
> documented in [docs/testing.md](docs/testing.md#-coverage), updated by hand when it moves.

# 🔨 Forkable-Test-Anvil

**Plan, generate, run and track web tests from one workspace — written in Python, powered by Playwright.**

Point it at a website and your requirements (typed text, PDF, Word, Excel, Jira or Azure DevOps). It writes test cases in a strict, checkable format, lets a person review and approve them, runs them in a real browser, keeps screenshots and traces as evidence, and files confirmed bugs in Jira or Azure DevOps without duplicates.

![Dashboard](docs/images/dashboard.png)

---

## ✨ What it does

| Step | What happens | Where |
|---|---|---|
| 📥 **Plan** | Pull requirements from pasted text, `.pdf` `.docx` `.xlsx` `.csv` `.md` `.txt` files, Jira issues/epics/boards/sprints/filters/JQL or Azure DevOps work items/queries | New plan |
| 🧠 **Generate** | Built-in rules (offline, no account) or an approved AI model writes test cases. The live page is opened first so element names are real | Plan page |
| 🧹 **Review** | Every case is checked by 10 quality rules. Cases that cannot pass honestly are blocked from approval. Unknowns become questions, not guesses | Case editor |
| ▶️ **Execute** | Approved cases run in Chromium with Playwright: real assertions, no fixed sleeps, a fresh browser context per case, safe host allow-list | Runs |
| 🧾 **Evidence** | Failure screenshot, Playwright trace, video (optional) and console log for every failure | Result page |
| 🐞 **Track** | A person confirms "product bug" → one click files it in Jira or Azure DevOps with evidence attached. Same failure twice? It links the open bug instead | Bugs |
| 🔄 **Sync** | Push approved cases to Azure DevOps Test Cases (with real steps) or Jira issues | Plan page |
| 🐍 **Export** | Download approved cases as a plain `pytest` + Playwright file for any CI pipeline | Plan page |
| 📚 **Knowledge base** | Glossaries and business rules are searched and added to AI prompts (RAG) | Knowledge base |

## 🛡️ Why the results can be trusted

Generated tests often fail in quiet ways: a "status 200" test that never checks the status, a correct redirect reported as a failure, a sentence used as a button name. Each of those has a rule here, and a test that proves the rule works. The repository ships a demo shop with **5 switchable planted bugs**: on the healthy shop every approved case passes, and with the bugs on, exactly the 5 matching cases fail — checked in CI on every change. See [docs/quality-gates.md](docs/quality-gates.md).

## 🧱 Tech stack (all Python on the server)

| Layer | Choice |
|---|---|
| Web app, sign-in, roles, admin | Django 6.1 (Django Software Foundation) |
| Pages that update live | Server-rendered templates + htmx 2 (vendored, no Node.js, no build step) |
| Charts | Chart.js 4 (vendored) |
| Browser automation | Playwright for Python 1.66 (Microsoft) |
| Database | SQLite out of the box, PostgreSQL for teams |
| Background jobs | Built-in database queue + `anvil_worker` command (no Redis needed) |
| Secrets | Fernet encryption from `cryptography` (PyCA) |
| AI (optional) | OpenAI, Anthropic, Azure OpenAI (Microsoft Foundry), or Groq (approved models only), over plain HTTPS |

Every dependency, its publisher and why it is here is listed in [SUPPLY-CHAIN.md](SUPPLY-CHAIN.md). A CI check fails the build if a denied or unreviewed package appears. Models and libraries from China-based companies are blocked by policy.

## 🚀 Quick start

Full beginner guides with screenshots-in-words: **[macOS](docs/setup-macos.md)** · **[Windows](docs/setup-windows.md)**.

You need **Python 3.12 or newer**. Open a terminal **in the project folder**, then:

| # | What | 🍎 macOS (Terminal) | 🪟 Windows (PowerShell) |
|---|---|---|---|
| 1 | Create a virtual environment | `python3 -m venv .venv` | `py -3 -m venv .venv` |
| 2 | Turn it on | `source .venv/bin/activate` | `.\.venv\Scripts\Activate.ps1` |
| 3 | Update pip | `python -m pip install --upgrade pip` | `python -m pip install --upgrade pip` |
| 4 | Install the app | `pip install -r requirements.txt` | `pip install -r requirements.txt` |
| 5 | Set up (keys, database, admin user, browser) | `python scripts/bootstrap.py` | `python scripts\bootstrap.py` |
| 6 | Start app + worker + demo shop | `python scripts/dev.py --demo` | `python scripts\dev.py --demo` |
| 7 | Open | http://127.0.0.1:8000 | http://127.0.0.1:8000 |

Stop everything with **Ctrl + C**. Next time you only need steps 2 and 6.

> 💡 Windows says *"running scripts is disabled"* at step 2? Run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once, answer `Y`, and try again. Details in [troubleshooting](docs/troubleshooting.md).

Have Docker instead? One command, no Python setup:

```bash
docker compose up
```

Open <http://localhost:8000>; the admin username and where to find the generated
password are printed to the console. See [docs/docker.md](docs/docker.md).

### 🎯 Your first test run (3 minutes)

1. Sign in with the admin account you created in step 5.
2. Click **✨ New plan** → title `Demo shop`, target URL `http://127.0.0.1:8765` → **Create plan**.
3. Wait a few seconds: 7 cases appear. Click **✅ Approve 6 lint-clean drafts**. The 7th, *Sign in with valid credentials*, is marked ❓ because nobody told the generator what a signed-in user should see — the user guide shows how to add that check in one minute.
4. Under **🔑 Test data**, set `username` = `demo_user`, `password` = `demo-pass-123` (tick *secret*), `wrong_password` = anything.
5. Press **▶️ Run**. All 6 approved cases pass on the healthy shop.
6. Stop with Ctrl + C, restart with `python scripts/dev.py --demo --bugs` and run again: the planted bugs show up as failures with screenshots.

The full walkthrough is in [docs/user-guide.md](docs/user-guide.md).

## 📖 Documentation

| Guide | For |
|---|---|
| 🍎 [Setup on macOS](docs/setup-macos.md) | First install, step by step |
| 🪟 [Setup on Windows](docs/setup-windows.md) | First install, step by step (PowerShell and Command Prompt) |
| 🐳 [Docker](docs/docker.md) | `docker compose up` — no local Python or browser install |
| ⚙️ [Configuration](docs/configuration.md) | Every `.env` setting, PostgreSQL, Chrome/Edge, visible browser |
| 🧭 [User guide](docs/user-guide.md) | Every screen, from plan to bug |
| 🧪 [Test case format](docs/test-case-format.md) | Steps, targets, checks, quality rules |
| 🤖 [AI providers](docs/ai-providers.md) | Choosing a provider, approved models, data handling |
| 🔗 [Jira and Azure DevOps](docs/integrations.md) | Tokens, permissions, pushing cases, filing bugs |
| 🏗️ [Architecture](docs/architecture.md) | How the parts fit together |
| ✅ [Quality gates](docs/quality-gates.md) | Known failure modes and how each is prevented |
| 🧰 [Testing this project](docs/testing.md) | Running and writing the test suite |
| 🚢 [Running for a team](docs/deployment.md) | Shared server, PostgreSQL, security checklist |
| 🆘 [Troubleshooting](docs/troubleshooting.md) | Fixes for common errors on macOS and Windows |
| 🌿 [Git workflow](docs/git-workflow.md) | Branches, commits, pushing to GitHub for the first time |
| 🔐 [Supply chain](SUPPLY-CHAIN.md) | Every dependency, the allow/deny policy |

## 🗂️ Project layout

```text
Forkable-Test-Anvil/
├── anvil/
│   ├── ai/            # step schema, quality linter, rules generator, AI providers, model policy
│   ├── core/          # workspaces, roles, settings, encrypted secrets, job queue, dashboard
│   ├── planning/      # test plans, cases, test data, requirement ingest
│   ├── execution/     # Playwright engine, runs, results, evidence, pytest export, worker
│   ├── integrations/  # Jira and Azure DevOps clients, bug filing, case push
│   └── knowledge/     # knowledge base and search
├── config/            # Django settings and URLs
├── demo_target/       # practice shop with 5 switchable planted bugs
├── docs/              # all guides
├── scripts/           # bootstrap.py, dev.py, check_supply_chain.py
├── static/ templates/ # UI (CSS, htmx, Chart.js, HTML)
├── supply-chain/      # policy.json allow/deny lists
└── tests/             # unit, integration and real-browser tests
```

## 🤝 Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md). In short: branch from `main`, keep `pytest`, `ruff` and the supply-chain check green, and describe the change in the pull request.

## 🔒 Security

Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## 📄 License

[MIT](LICENSE) © 2026 Anti Errorist
