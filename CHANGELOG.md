# 📝 Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-18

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
- 🛠️ Demo shop with 5 switchable planted bugs and a CI quality gate on macOS, Windows and Linux.
- 🔐 Supply-chain allow/deny policy checked in CI.
- 📖 Beginner documentation for macOS and Windows.

### Known limitations

- Jira and Azure DevOps clients are tested against a simulated server; confirm with **Test connection** on your own site.
- Xray and Zephyr test management are not supported yet; Jira cases use a normal issue type.
- Knowledge-base search runs in Python, which suits pilot-sized document sets.
- No OCR for scanned PDFs.
