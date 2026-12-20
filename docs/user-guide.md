# 🧭 User guide — from requirement to bug ticket

This walkthrough uses the built-in demo shop, so you can follow it without any account or API key. Start everything first:

| 🍎 macOS | 🪟 Windows |
|---|---|
| `python scripts/dev.py --demo` | `python scripts\dev.py --demo` |

Then open <http://127.0.0.1:8000>.

---

## 1. 🔑 Sign in

![Sign-in page](images/login.png)

Use the admin account created by `bootstrap.py`. Tick **Keep me signed in** to stay signed in for 14 days (`ANVIL_REMEMBER_ME_DAYS`); without it, the session ends when the browser closes. After 5 wrong passwords for one username, sign-in pauses for 15 minutes. The 🌓 button in the corner switches to dark mode, here too:

![Sign-in page in dark mode](images/login-dark.png)

 New colleagues get accounts at **/admin/** (admins only) and are then added to a workspace under **⚙️ Settings → 👥 Members**.

### Roles

| Role | Can do |
|---|---|
| 👀 Viewer | See everything in the workspace |
| 🧪 QA engineer | Create plans, edit cases, add test data, run tests, confirm failure causes |
| 🧭 QA lead | Everything above + approve or reject cases, file bugs, push cases to Jira / Azure DevOps, delete plans |
| 🛠️ Workspace admin | Everything above + change settings, keys and members |

## 2. 📊 Dashboard

![Dashboard](images/dashboard.png)

| Card | Meaning |
|---|---|
| Test plans / Test cases | Totals, with the number of approved cases |
| Need clarification | Cases waiting for a person to answer a question |
| Pass rate (approved cases) | Uses the **latest result of each approved case**. Blocked cases, and failures a person confirmed as test, data or environment problems, are left out, so neither looks like a product failure. |
| Current state donut | Passed, failed, test problem (confirmed not a product bug), blocked, error and not run yet |

## 3. ✨ Create a test plan

![New plan form](images/new-plan.png)

| Field | What to enter |
|---|---|
| Title | Something people recognise, e.g. *Checkout release 2.4* |
| Target URL | The site under test, e.g. `http://127.0.0.1:8765`. **Use a test or staging site, never production.** |
| Requirements (paste text) | User stories, acceptance criteria, anything. Lines starting with `-`, `1.`, `AC1:`, `Given/When/Then` become traceable draft cases. |
| Requirement files | Any mix of `.pdf` `.docx` `.xlsx` `.csv` `.md` `.txt` (scanned PDFs need selectable text) |
| Jira | One per line: `KAN-12`, an issue URL, an epic (its child issues come too), a board URL, a sprint URL, a saved-filter URL (`...?filter=10001`), or a JQL query |
| Azure DevOps | One per line: `1234`, a work item URL, a saved query URL, or a WIQL query starting with `SELECT` |
| Instructions | What to focus on or avoid |
| Open the target page first | Recommended. The generator reads the page's accessibility tree so element names in steps are real. |

Jira takes an epic (its child stories come too) and a saved filter's link, alongside issues, boards, sprints and JQL:

![Jira field with an epic and a saved filter](images/new-plan-jira.png)

Press **🚀 Create plan and generate cases**. The worker does the rest; the page refreshes itself when done.

## 4. 🧹 Review the generated cases

![Generated plan](images/plan-generated.png)

Every case gets a status and a lint result:

| Status | Meaning | Can run? |
|---|---|---|
| 📝 Draft | Generated or edited, waiting for a QA lead | No |
| ❓ Needs clarification | The generator could not know what "correct" looks like and asked a question | No |
| ✅ Approved | A lead checked it and it passes every lint error rule | **Yes** |
| 🚫 Rejected | Not wanted | No |

| Lint badge | Meaning |
|---|---|
| `clean` | Passes every rule |
| `n warning(s)` | Advice, for example a CSS selector that may break easily |
| `n error(s)` | Blocks approval, for example "this case never checks anything" |

**✅ Approve lint-clean drafts** approves every draft without errors in one click. Read them first — approval means *a person agrees this test is right*.

## 5. ✏️ Answer a clarification and edit a case

![Case editor](images/case-editor.png)

The demo's *Sign in with valid credentials* case asks: *What should a signed-in user see?* Answer by adding checks to the **Steps** box. Replace the steps with:

```json
[
  {"action": "goto", "url": "/login"},
  {"action": "fill", "target": {"by": "label", "value": "Username"}, "value": "{{data.username}}"},
  {"action": "fill", "target": {"by": "label", "value": "Password"}, "value": "{{data.password}}"},
  {"action": "click", "target": {"by": "role", "role": "button", "name": "Sign in"}},
  {"action": "assert", "check": "url_contains", "expected": "/products"},
  {"action": "assert", "check": "visible", "target": {"by": "role", "role": "heading", "name": "Products", "exact": true}}
]
```

Then **✅ Save and approve** (QA lead) or **💾 Save as clarified (draft)** (QA engineer). The right-hand panel shows the steps in plain English and a format cheat sheet. Full reference: [test case format](test-case-format.md).

> ✍️ Editing an approved case sends it back to review, so nothing changes silently.

## 6. 🔑 Add test data

![Plan with test data](images/plan-approved.png)

The **Test data** table lists every key the cases use. Fill in the values:

| Key | Demo value | Secret? |
|---|---|---|
| `username` | `demo_user` | no |
| `password` | `demo-pass-123` | ✅ yes — encrypted, never shown again |
| `wrong_password` | anything else | no |

A case whose data is missing is **⛔ Blocked**, not failed, and says which key is missing.

## 7. ▶️ Run

Press **▶️ Run n approved** on the plan page. Tick **show browser** to watch it happen on your screen (local use only). Tick **keep session** to carry cookies and local storage from one case to the next, so a case can start already signed in; leave it off to keep cases independent. To run one approved case on its own, press **▶️ Run** on its row, or **▶️ Run this case** in the case editor.

![Finished run](images/run-finished.png)

| Result | Meaning |
|---|---|
| ✅ Passed | Every step and check held |
| ❌ Failed | A check did not hold (*a check did not hold*) or an element could not be found (*element not found or ambiguous*) |
| ⛔ Blocked | Missing test data, manual steps, or a target host that is not allowed |
| ⚠️ Error | The page could not load or the browser crashed — usually the environment, not the product |

The screenshot above comes from the shop with `--bugs`: 5 planted bugs, 5 failures, each with a clear message.

A one-case run says which case it covers, and **🔁 Run again** repeats just that case:

![Run of one case](images/run-single-case.png)

## 8. 🔎 Read a result and triage it

![Result detail](images/result-detail.png)

- 👣 **Steps** shows each step with its time; the failing one is red, later ones are skipped.
- 📸 **Screenshot at failure** shows the page at that moment (here the heading reads *Prodcts*).
- 🎞️ **Trace** opens with `python -m playwright show-trace trace.zip` (not recorded for cases with secret data unless you allow it).
- 🖥️ **Console log** shows browser errors.

Each failure has a **suggested cause**. Confirm the real one:

| Cause | Use when |
|---|---|
| 🐞 Product bug | The application is wrong |
| 🧪 Test needs updating | The page changed on purpose, or the target is wrong |
| 🌐 Environment problem | Server down, slow network, bad deployment |
| 🔑 Missing test data | A value is missing or expired |
| 🙅 Not a bug | Works as designed |

## 9. 🐞 File the bug

![Bugs page](images/bugs.png)

Only results confirmed as **Product bug** can be filed. On the result page a QA lead clicks **🎯 File in Jira** or **🔷 File in Azure DevOps**:

| What you get | Detail |
|---|---|
| Title that describes the failure | e.g. *Expected: the heading "Products" is visible - failed (TC-006)* |
| Repro steps | Preconditions, numbered steps, expected and actual result, environment, run number |
| Evidence attached | Screenshot, trace (when recorded), console log |
| No duplicates | The failure's fingerprint is stored as a label (Jira) or tag (Azure DevOps). If an open bug already has it, Anvil links that one instead of creating another. |

## 10. 🔄 Push cases and 🐍 export scripts

| Button (plan page) | Result |
|---|---|
| 🔷 Push to Azure DevOps | One *Test Case* work item per approved case, with real test steps; added to your test plan/suite if their IDs are set |
| 🎯 Push to Jira | One issue per approved case, using the issue type from Settings (default *Task*) and the label `anvil-test-case` |
| ⬇️ Export pytest | A standalone `pytest` + Playwright file of all approved cases |

Run an exported file anywhere:

| Step | 🍎 macOS | 🪟 Windows (PowerShell) |
|---|---|---|
| Install | `pip install pytest playwright` then `python -m playwright install chromium` | same |
| Point at the site | `export ANVIL_BASE_URL=http://127.0.0.1:8765` | `$env:ANVIL_BASE_URL = "http://127.0.0.1:8765"` |
| Give test data | `export ANVIL_DATA_USERNAME=demo_user` | `$env:ANVIL_DATA_USERNAME = "demo_user"` |
| Run | `pytest test_demo_shop.py -v` | `pytest test_demo_shop.py -v` |

## 11. 📚 Knowledge base

![Knowledge base](images/knowledge.png)

Upload glossaries, business rules or specs (or paste text). When an **AI provider** generates a plan, the most relevant passages are added to its prompt. Try the search box to see what would be picked. Embeddings run offline by default; OpenAI embeddings can be chosen in Settings.

## 12. ⚙️ Settings and 🕑 Activity

![Settings blocking a denied model](images/settings-policy.png)

Settings holds the AI provider, Jira, Azure DevOps, allowed target hosts and members. A model from the deny-list is refused with the reason, as shown above. The **Activity** page records who did what and when.

## 🌓 Dark mode and phones

The 🌓 button switches light and dark themes (remembered per browser). The layout adapts to small screens.

![Dark dashboard](images/dashboard-dark.png)
