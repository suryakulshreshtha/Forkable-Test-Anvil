# 🏗️ Architecture

```mermaid
flowchart TB
    U[👤 Browser] --> W[Django web app<br>templates + htmx]
    W --> DB[(SQLite or PostgreSQL)]
    W -->|enqueue job| Q[(Job table)]
    Q --> K[anvil_worker]
    K --> G[Generator<br>rules or AI provider]
    K --> E[Playwright engine<br>own thread]
    E --> T[App under test]
    E --> F[(Evidence files<br>screenshots, traces)]
    K --> DB
    W --> I[Jira / Azure DevOps clients]
    G --> A[AI provider HTTPS API]
```

## 🧩 Components

| Part | Code | Responsibility |
|---|---|---|
| Web app | `anvil/*/views.py`, `templates/` | Pages, forms, permissions. Never runs a browser itself. |
| Job queue | `anvil/core/queue.py` | Jobs stored in the database. A job is claimed with a compare-and-swap `UPDATE … WHERE status='queued'`, so two workers never take the same job. Failed jobs record the error; retries are supported. |
| Worker | `manage.py anvil_worker` | Runs jobs: `generate_plan`, `run_plan`, `index_document`. Sends a heartbeat so the UI can warn when no worker is running. |
| Step schema | `anvil/ai/schema.py` | The one test-step format shared by everything |
| Linter | `anvil/ai/linter.py` | 10 rules that block untrustworthy cases from approval |
| Rules generator | `anvil/ai/rules_engine.py` | Offline generation from the page's accessibility snapshot |
| AI providers | `anvil/ai/providers.py`, `policy.py` | Plain HTTPS calls; allow-list and deny-list checked before every call |
| Engine | `anvil/execution/engine.py` | Runs cases with Playwright: structured locators, real assertions, evidence, failure classification, host allow-list |
| Export | `anvil/execution/codegen.py` | Approved cases → standalone pytest file |
| Integrations | `anvil/integrations/` | Jira and Azure DevOps clients, bug filing with dedupe, case push |
| Knowledge base | `anvil/knowledge/` | Chunking, embeddings, similarity search |
| Vault | `anvil/core/vault.py` | Fernet encryption for keys, tokens and secret test data |

## 🧵 Why the engine runs in its own thread

Playwright's synchronous API runs an event loop inside its thread, and Django refuses database calls from a thread with a running event loop. The worker therefore runs the browser in a separate thread (`anvil/execution/threads.py`) and streams each case's outcome back to the main thread, which saves it. That is why results appear one by one while a run is in progress.

## 🗃️ Data model

```mermaid
erDiagram
    Workspace ||--o{ Membership : has
    Workspace ||--|| WorkspaceSettings : has
    Workspace ||--o{ Secret : stores
    Workspace ||--o{ TestPlan : owns
    TestPlan ||--o{ RequirementSource : from
    TestPlan ||--o{ TestCase : contains
    TestPlan ||--o{ TestDataItem : needs
    TestPlan ||--o{ Run : executed_by
    Run ||--o{ CaseResult : produces
    TestCase ||--o{ CaseResult : has
    CaseResult ||--o{ BugLink : filed_as
    Workspace ||--o{ KnowledgeDocument : knows
    KnowledgeDocument ||--o{ KnowledgeChunk : split_into
    Workspace ||--o{ ActivityLog : records
```

## 🔁 Lifecycle of a case

```mermaid
stateDiagram-v2
    [*] --> Draft: generated / created
    [*] --> NeedsClarification: generator asked a question
    NeedsClarification --> Draft: person adds the missing checks
    Draft --> Approved: QA lead approves (no lint errors)
    Approved --> Draft: case edited
    Draft --> Rejected
    Rejected --> Draft
    Approved --> [*]: runs
```

## 🛡️ Security model

| Concern | Measure |
|---|---|
| Who sees what | Every query is filtered by the user's current workspace; evidence files are served only to members of the run's workspace |
| Who does what | Four roles checked on every view (viewer, QA engineer, QA lead, workspace admin) |
| Stored secrets | Encrypted with Fernet; key only in the environment; only the last 4 characters are ever shown |
| Secrets in logs | Masking filter on all logs; secret test data replaced by `••••` in step logs, messages and console output |
| Secrets in traces | Cases using secret data are not traced unless `ANVIL_TRACE_WITH_SECRETS=true` |
| Where tests go | A run may only open its plan's host plus hosts an admin allowed |
| Web basics | Django CSRF protection, `HttpOnly` + `SameSite=Lax` cookies, `X-Frame-Options: DENY`, `nosniff`, strict referrer policy; secure cookies and optional HSTS when `DEBUG=false` |
| Dependencies | Pinned versions, allow-list/deny-list checked in CI ([SUPPLY-CHAIN.md](../SUPPLY-CHAIN.md)) |
