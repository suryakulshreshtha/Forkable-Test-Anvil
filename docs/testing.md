# 🧰 Testing this project

## ▶️ Run the tests

First install the developer tools (once, with the virtual environment on):

| 🍎 macOS | 🪟 Windows |
|---|---|
| `pip install -r requirements-dev.txt` | `pip install -r requirements-dev.txt` |
| `python -m playwright install chromium` | `python -m playwright install chromium` |

| Goal | Command |
|---|---|
| Everything (about a minute) | `python -m pytest` |
| Only fast tests, no browser | `python -m pytest -m "not browser"` |
| Only the real-browser gates | `python -m pytest -m browser` |
| One file | `python -m pytest tests/test_linter_and_schema.py` |
| One test, with output | `python -m pytest -k planted_bug -s` |
| Stop at the first failure | `python -m pytest -x` |
| Use installed Chrome instead of Playwright's Chromium | macOS: `ANVIL_BROWSER_CHANNEL=chrome python -m pytest` · PowerShell: `$env:ANVIL_BROWSER_CHANNEL="chrome"; python -m pytest` |

Browser tests are skipped automatically, with the reason, when no browser can be launched.

## 🧹 Lint, format and policy

| Check | Command |
|---|---|
| Lint | `ruff check .` |
| Fix what can be fixed automatically | `ruff check . --fix` |
| Format | `ruff format .` |
| Type check | `mypy` (needs `DJANGO_SETTINGS_MODULE=config.settings_test`) |
| Supply-chain policy | `python scripts/check_supply_chain.py` |
| Show installed packages and publishers | `python scripts/check_supply_chain.py --report` |
| Migrations match models | macOS: `DJANGO_SETTINGS_MODULE=config.settings_test python manage.py makemigrations --check --dry-run` |

Running `pre-commit install` once makes the lint and format checks run automatically on
`git commit`, on the files you changed; see [CONTRIBUTING.md](../CONTRIBUTING.md).

## 📊 Coverage

```bash
python -m pytest --cov=anvil --cov=config --cov=demo_target --cov=scripts --cov-report=term-missing
```

`pyproject.toml`'s `[tool.coverage.*]` sections set the scope (`anvil`, `config`, `demo_target`,
`scripts`; migrations excluded) and a `fail_under = 70`, which is what the suite actually measures
today, not an aspirational number. Lines marked `# pragma: no cover` (a handful of
can't-happen branches and last-resort safety nets) are excluded on purpose.

CI runs this on the `ubuntu-latest` / Python 3.13 leg of the test matrix only (the full test
command, unchanged, still runs on every OS and Python version); one leg is enough to enforce the
floor without multiplying the chance that an unrelated, OS-specific branch nudges the number
below 70% on a platform that isn't actually missing any tests.

The README's coverage badge is a static image with the last number measured this way; it does
not update itself, so re-measure and edit the badge's text by hand (see
[README.md](../README.md)) whenever coverage moves meaningfully.

## 🗂️ What is tested where

| File | Covers |
|---|---|
| `test_linter_and_schema.py` | Step format and every quality rule |
| `test_policy_and_providers.py` | Model allow/deny lists; exact request shapes for each AI provider (no network) |
| `test_text_and_urls.py` | URL trimming, Jira/Azure DevOps reference parsing, rich-text conversion, test-steps XML, log masking |
| `test_core.py` | Encryption, wrong-key errors, job queue claiming, failures and retries |
| `test_generation.py` | Rules generator, clarification questions, AI reply repair, failure recording |
| `test_integrations.py` | Jira/Azure DevOps requests (simulated server), bug titles, evidence, duplicate linking |
| `test_views.py` | Every page, roles and permissions, settings, secrets masking, export, cross-workspace isolation |
| `test_supply_chain.py` | The policy itself and that requirements files only list reviewed packages |
| `test_engine_browser.py` 🌐 | Real-browser quality gate against the demo shop (healthy and buggy) |
| `test_full_flow_browser.py` 🌐 | Generate → review → run through the worker → evidence → exported pytest file |
| `test_live_integrations.py` 🔐 | Optional, opt-in only: real Jira/Azure DevOps/AI provider connections — see below |

## ✍️ Writing a new test

- Put it in `tests/`, name the file `test_*.py` and the function `test_*`.
- Need the database? Use the `workspace`, `users` or `client_for` fixtures from `tests/conftest.py`.
- Need a real browser? Add `pytestmark = pytest.mark.browser` and use the `demo_site` / `buggy_site` fixtures.
- Never call real Jira, Azure DevOps or AI APIs from an ordinary test; use the fake session pattern in
  `test_integrations.py`. The one deliberate exception is `test_live_integrations.py`, described next —
  it exists precisely so real calls stay out of every other test.

## 🔐 Live integration smoke tests

`test_live_integrations.py` checks a real Jira site, Azure DevOps project or AI provider the same way
Settings → Test connection does, from the command line. Every test in it is skipped, with the reason
printed, unless its own environment variables are set — nothing here runs by default, locally or in CI,
and nothing in the file asks for, stores or prints a credential.

| To test | Set these environment variables |
|---|---|
| Jira | `ANVIL_LIVE_JIRA_BASE_URL`, `ANVIL_LIVE_JIRA_EMAIL`, `ANVIL_LIVE_JIRA_TOKEN` |
| Azure DevOps | `ANVIL_LIVE_ADO_ORG_URL`, `ANVIL_LIVE_ADO_PROJECT`, `ANVIL_LIVE_ADO_PAT` |
| An AI provider | `ANVIL_LIVE_AI_PROVIDER` (`openai`, `groq`, `azure_openai` or `anthropic`), `ANVIL_LIVE_AI_MODEL`, `ANVIL_LIVE_AI_API_KEY`; for `azure_openai` also `ANVIL_LIVE_AI_AZURE_ENDPOINT` and `ANVIL_LIVE_AI_AZURE_DEPLOYMENT` |

Each group is independent: set only the ones you want to check. Values are the same ones described in
[docs/integrations.md](integrations.md) (Jira API token, Azure DevOps PAT) and
[docs/ai-providers.md](ai-providers.md) (API key, approved model name).

```bash
ANVIL_LIVE_JIRA_BASE_URL=https://your-team.atlassian.net \
ANVIL_LIVE_JIRA_EMAIL=you@company.com \
ANVIL_LIVE_JIRA_TOKEN=your-api-token \
python -m pytest tests/test_live_integrations.py -v
```

**Never** export these in a shared shell profile, a `.env` file, or any CI configuration — they are
for a one-off local check only, typed in the same terminal command you run the test from. Export only
the variables for the one integration you are checking, and close the terminal (or unset them)
afterwards.

## 📸 Retaking the documentation screenshots

`docs/images` is made by `scripts/take_screenshots.py`. It starts a throwaway copy of the app,
worker and demo shop (planted bugs on, port 8765) in a temporary folder, walks the user guide in
Chromium with demo data only, and saves every screen at 1366 px wide (the phone view at 390 px).
The banner and social card are artwork and are left alone.

| 🍎 macOS | 🪟 Windows |
|---|---|
| `python scripts/take_screenshots.py` | `python scripts\take_screenshots.py` |

Add `--out some/folder` to save them elsewhere and compare before replacing. Only commit the screens that
really changed, so the history shows what moved. The committed images are reduced to 256 colours
(as the first ones were) to keep the repository small; any PNG optimiser does this. The script is left
out of the coverage measurement, because it needs a running app and browser.

## 🤖 Continuous integration

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:

| Job | Steps |
|---|---|
| Workflow security | [zizmor](https://docs.zizmor.sh) over `.github/workflows`: fails on unpinned actions, credentials left in the checkout, template injection |
| Lint | supply-chain check, `ruff check`, `ruff format --check`, `mypy`, migrations check |
| Tests | macOS, Windows and Ubuntu × Python 3.12 and 3.13: install, Playwright Chromium, full `pytest`, supply-chain check; the Ubuntu/3.13 leg also runs with coverage and fails under 70% |
| Docker | Builds the image from `Dockerfile`/`docker-compose.yml`, starts it, and checks the web app answers at `/login/` — see [docs/docker.md](docker.md) |

When a test fails in CI, `tests/conftest.py` also reports it as an error annotation: the test's
name, file, line and assertion appear on the run's summary page, so you can see which test failed
on which OS without opening the job log.
