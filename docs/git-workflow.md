# 🌿 Git workflow

## 🪪 1. Set your identity (once per computer)

Use the name and the **masked email** shown on GitHub under **Settings → Emails** ("Keep my email addresses private"). It looks like `12345678+username@users.noreply.github.com` and keeps your real address out of public history.

| What | Command (macOS and Windows) |
|---|---|
| Name | `git config --global user.name "anti errorist"` |
| Masked email | `git config --global user.email "<id>+<username>@users.noreply.github.com"` |
| Check | `git config --global --list` |
| Default branch name `main` | `git config --global init.defaultBranch main` |

Line endings are handled by the project's `.gitattributes`, so macOS and Windows produce identical files.

To use an identity for **this repository only**, run the same commands inside the project folder without `--global`.

## 🚀 2. Put the project on GitHub for the first time

1. On GitHub: **New repository** → name `Forkable-Test-Anvil` → leave *Add a README* **unticked** (the project already has one) → **Create repository**.
2. In the project folder:

| Step | Command |
|---|---|
| Check the history is there | `git log --oneline` |
| Connect to GitHub (copy the URL GitHub shows) | `git remote add origin https://github.com/<username>/Forkable-Test-Anvil.git` |
| Upload the branch | `git push -u origin main` |
| Upload the version tag | `git push origin v0.1.0` |

GitHub asks you to sign in the first time; follow its prompt (browser sign-in or a personal access token).

### 🖼️ Repository page: description, topics and social preview

**One command for the description and all 20 topics** (after the first push). It previews the change and waits for you to type `yes`:

| 🍎 macOS | 🪟 Windows |
|---|---|
| `python3 scripts/github_about.py --dry-run` (preview only) | `py scripts\github_about.py --dry-run` |
| `python3 scripts/github_about.py` | `py scripts\github_about.py` |
| `python3 scripts/github_about.py --bio detailed` | `py scripts\github_about.py --bio detailed` |

It uses your GitHub CLI sign-in if you have one, otherwise it asks for a token (hidden). Create one at **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**: *Repository access* → only `Forkable-Test-Anvil`; *Repository permissions* → **Administration: Read and write**.

| Item | Where on GitHub (by hand) |
|---|---|
| Description and topics | Repository main page → ⚙️ next to **About** → fill in, **Save changes** |
| Social preview image | **Settings** → **General** → **Social preview** → **Edit** → **Upload an image…** → choose `docs/images/social-card.png` (1280 × 640 PNG) |

## 🌱 3. Everyday flow

```mermaid
gitGraph
    commit id: "main"
    branch feat/xray-support
    commit id: "feat: ..."
    commit id: "test: ..."
    checkout main
    merge feat/xray-support id: "PR merged"
```

| Step | Command |
|---|---|
| Get the latest `main` | `git switch main` then `git pull` |
| Start a branch | `git switch -c feat/short-description` |
| See what changed | `git status` and `git diff` |
| Stage files | `git add <file>` (or `git add -A` for everything) |
| Commit | `git commit -m "feat(execution): add hover check"` |
| Upload the branch | `git push -u origin feat/short-description` |
| Open a pull request | On GitHub, click **Compare & pull request** |

## ✍️ 4. Commit messages

This project uses [Conventional Commits](https://www.conventionalcommits.org/):

| Type | Use for | Example |
|---|---|---|
| `feat` | A new feature | `feat(integrations): push cases to Xray` |
| `fix` | A bug fix | `fix(engine): handle empty 404 bodies in Chromium` |
| `docs` | Documentation only | `docs: add Windows proxy notes` |
| `test` | Tests only | `test: cover WIQL saved queries` |
| `refactor` | Code change without behaviour change | `refactor(queue): simplify claim loop` |
| `chore` | Tooling, dependencies | `chore(deps): bump playwright to 1.67.0` |
| `ci` | CI configuration | `ci: add Python 3.14 to the matrix` |

## 🏷️ 5. Releases

| Step | Command |
|---|---|
| Update `CHANGELOG.md` and the version in `anvil/__init__.py` and `pyproject.toml` | — |
| Commit | `git commit -am "chore(release): v0.2.0"` |
| Tag | `git tag -a v0.2.0 -m "v0.2.0"` |
| Push | `git push && git push origin v0.2.0` |
| On GitHub | **Releases → Draft a new release** → pick the tag → paste the changelog section |

## 🧯 6. Undo cheat sheet

| Oops | Command |
|---|---|
| Unstage a file | `git restore --staged <file>` |
| Throw away local changes to a file | `git restore <file>` |
| Fix the last commit message (not pushed yet) | `git commit --amend` |
| Undo the last commit but keep the changes (not pushed yet) | `git reset --soft HEAD~1` |
| Undo a pushed commit safely | `git revert <commit>` |
| Change the author of **all** commits to your current identity (before first push) | `git rebase -r --root --exec "git commit --amend --no-edit --reset-author"` |

> 🔐 Never commit `.env`, `var/`, API keys or tokens. `.gitignore` already excludes them; check `git status` before every commit.
