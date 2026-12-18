# 🔗 Jira and Azure DevOps

Anvil can **read** requirements from Jira and Azure DevOps, **push** approved test cases to them, and **file** confirmed bugs with evidence.

> ℹ️ The clients follow each vendor's documented REST API (Jira Cloud REST v3, Azure DevOps REST 7.1). The automated tests check the exact requests with a simulated server; use **🔌 Test connection** in Settings to confirm your own site works before relying on it.

---

## 🎯 Jira Cloud

### 1. Create an API token

| Step | Where |
|---|---|
| Sign in to Atlassian and open **API tokens** | <https://id.atlassian.com/manage-profile/security/api-tokens> |
| **Create API token**, name it `Forkable-Test-Anvil`, copy it | It is shown only once |

### 2. Fill in Settings → 🎯 Jira

| Field | Example | Notes |
|---|---|---|
| Jira site URL | `https://your-team.atlassian.net` | Pasting a full board URL is fine; it is trimmed to the site |
| Jira account email | `you@company.com` | The account that owns the token |
| Project key | `KAN` | Letters (and digits), uppercase |
| Issue type for bugs | `Bug` | Must exist in the project |
| Issue type for test cases | `Task` | Jira has no built-in test case type. Ask your Jira admin to create a **Test Case** issue type and enter it here for clarity. |
| Jira API token | *(paste)* | Encrypted on save |

Click **🔌 Test connection** → *Connected to Jira as …*

### 3. What you can paste as a requirement source

| You paste | Anvil reads |
|---|---|
| `KAN-12` or `https://your-team.atlassian.net/browse/KAN-12` | That issue |
| A board URL `.../boards/3` | Issues on the board (up to 50) |
| A URL with `sprint=31` | Issues in that sprint |
| A URL with `selectedIssue=KAN-9` | That issue |
| Any other text, e.g. `project = KAN AND sprint in openSprints()` | A JQL search (up to 50) |

The summary and description (rich text converted to plain text) become requirement text.

### 4. What gets created

| Action | Jira result |
|---|---|
| 🎯 Push to Jira (plan page) | One issue per approved case: title `TC-001 …`, description with preconditions, numbered steps, expected result and covered requirements, labels `anvil-test-case` and `anvil-plan-<id>` |
| 🎯 File in Jira (result page) | A bug with a failure-describing title, repro sections, priority from the case, labels `anvil` and `anvil-fp-<fingerprint>`, plus screenshot / trace / console log attachments |

**No duplicates:** before filing, Anvil searches the project for an open issue (status category not *Done*) with the same `anvil-fp-…` label. If one exists, it is linked instead. Pushing cases twice skips cases already pushed.

---

## 🔷 Azure DevOps Services

### 1. Create a personal access token (PAT)

| Step | Where |
|---|---|
| Open **User settings → Personal access tokens** in Azure DevOps | top-right menu next to your picture |
| **New Token**, name `Forkable-Test-Anvil`, choose your organization and an expiry date | |
| Scopes: **Work Items → Read & write**; and, to add cases to a test suite, **Test Management → Read & write** | Give no more than this |
| Copy the token | It is shown only once |

### 2. Fill in Settings → 🔷 Azure DevOps

| Field | Example | Notes |
|---|---|---|
| Organization URL | `https://dev.azure.com/your-org` | A longer URL is trimmed to the organization |
| Project name | `Web Shop` | Exactly as in Azure DevOps |
| Test plan ID *(optional)* | `120` | From the Test Plans URL `.../_testPlans/define?planId=120` |
| Test suite ID *(optional)* | `121` | From the same URL `...&suiteId=121` |
| PAT | *(paste)* | Encrypted on save |

Click **🔌 Test connection** → *Connected to Azure DevOps project …*

### 3. What you can paste as a requirement source

| You paste | Anvil reads |
|---|---|
| `1234` or a work item URL `.../_workitems/edit/1234` | That work item: title, description, acceptance criteria |
| A saved query URL `.../_queries/query/<id>/` | The query's work items (up to 50) |
| A WIQL query starting with `SELECT` | Its work items (up to 50) |

### 4. What gets created

| Action | Azure DevOps result |
|---|---|
| 🔷 Push to Azure DevOps | One **Test Case** work item per approved case with real test steps (action + expected result per step), tags `anvil; anvil-plan-<id>`. Added to the test plan/suite when both IDs are set. |
| 🔷 File in Azure DevOps | A **Bug** with repro steps, priority (high → 1, medium → 2, low → 3), tags `anvil; anvil-fp-<fingerprint>`, and attached screenshot / trace / console log |

**No duplicates:** before filing, Anvil looks for a bug with the same `anvil-fp-…` tag that is not *Closed, Done, Removed* or *Resolved*, and links it instead.

---

## 🆘 Common integration errors

| Message | Fix |
|---|---|
| `HTTP 401 … rejected` | Wrong email/token or PAT, or the PAT expired. Paste a new one. |
| `HTTP 403 … lacks permission` | The account cannot create issues/work items in that project, or the PAT lacks a scope above. |
| `HTTP 404 … Not found` | Check the site URL, project key/name, or IDs. |
| `HTTP 400` mentioning `issuetype` | The issue type name does not exist in that Jira project. |
| `HTTP 400` mentioning `priority` | Your Jira project has no *High/Medium/Low* priorities; Anvil retries without priority automatically. |
| `Could not reach …` | Network or proxy problem; Anvil already retried 3 times. |
