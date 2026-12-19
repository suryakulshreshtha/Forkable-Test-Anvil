# 🤝 Contributing

Thanks for helping improve Forkable-Test-Anvil!

## 🛠️ Set up

Follow the [macOS](docs/setup-macos.md) or [Windows](docs/setup-windows.md) guide, then install the developer tools:

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
```

Optional but recommended: run the lint and format checks automatically before each commit.

```bash
pre-commit install
```

This runs `ruff check` and `ruff format` on the files you changed, so a lint or formatting
problem is caught before you push rather than in CI. Run it over everything at once with
`pre-commit run --all-files`.

## 🔁 Workflow

1. Create a branch from `main`: `git switch -c feat/short-description`.
2. Make the change, with tests.
3. Run the checks below until they are all green.
4. Commit using [Conventional Commits](docs/git-workflow.md).
5. Open a pull request and fill in the template.

## ✅ Checks

| Check | Command |
|---|---|
| Tests (including real-browser gates) | `python -m pytest` |
| Lint | `ruff check .` |
| Format | `ruff format .` |
| Type check | `mypy` (with `DJANGO_SETTINGS_MODULE=config.settings_test`) |
| Supply-chain policy | `python scripts/check_supply_chain.py` |
| Migrations up to date | `python manage.py makemigrations --check --dry-run` (with `DJANGO_SETTINGS_MODULE=config.settings_test`) |

## 📐 House rules

- **Results must stay trustworthy.** Any change to the engine, linter or generator needs a test that would fail if a false pass or false failure crept in. The demo-shop gate must stay exact.
- **No new dependency without review.** Follow [SUPPLY-CHAIN.md](SUPPLY-CHAIN.md#-adding-a-dependency).
- **No secrets in code, tests, fixtures, logs or screenshots.**
- **Plain words in the UI and docs.** Write for a QA engineer on their first day.
- **Both platforms.** Paths with `pathlib`, text files read and written as UTF-8, commands documented for macOS and Windows.
- Keep functions small and named for what they do; prefer clear code over comments.

## 🗃️ Database changes

Change models, then `python manage.py makemigrations`, and commit the new migration file together with the model change.
