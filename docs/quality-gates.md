# ✅ Quality gates

Generated tests are only useful if their results are true. This page lists the failure modes found when reviewing an earlier AI test tool, how Forkable-Test-Anvil prevents each one, and which automated test proves it.

| # | Failure mode | Prevention | Proven by |
|---|---|---|---|
| 1 | A "status 200" test passes without ever checking the status (false pass) | `status_equals` reads the real status of the last page load; a case without any check cannot be approved (L001) | `tests/test_engine_browser.py::test_buggy_site_each_planted_bug_is_caught` (soft 404 caught), `tests/test_linter_and_schema.py::test_case_without_any_check_is_an_error` |
| 2 | Correct behaviour (an HTTP→HTTPS redirect, a 404 page) reported as a failure by a blanket "negative test expects an error" rule | Each case carries its own explicit checks; the redirect test is generated as a **positive** test; negative tests must check the specific error (L008) | `tests/test_generation.py::test_rules_engine_covers_health_errors_https_login_and_requirements`, `test_negative_case_must_check_a_specific_error` |
| 3 | A sentence used as a locator ("Could not find 'into the Username field…' button") | Targets are structured (role + name, label, …) and validated (L000); generation reads the live page so names are real; ambiguous targets fail loudly | `test_sentence_as_target_is_not_valid_schema`, `test_ambiguous_or_missing_targets_are_locator_failures`, `test_probe_returns_an_accessibility_snapshot` |
| 4 | Steps that are only comments, plus fixed 1-second waits | Unknown actions are rejected; fixed waits are rejected (L003); checks wait for conditions instead | `test_fixed_wait_is_rejected` |
| 5 | A "slow network" test passes without throttling anything | `throttle` really applies network conditions through the Chrome DevTools Protocol | `test_healthy_site_every_case_passes` (TC-005 runs throttled) |
| 6 | Invented test data ("Phone Number") makes a case fail in 0 seconds | Placeholders must be declared (L004); missing data makes the case **Blocked**, not Failed | `test_undeclared_data_placeholder_is_rejected`, `test_missing_data_blocks_instead_of_failing` |
| 7 | "Needs clarification" cases counted as failures and offered for bug filing | They cannot be approved, so they never run; blocked results never count as failures; only confirmed product bugs can be filed | `test_unknown_success_criteria_are_asked_not_guessed`, `test_unconfirmed_failures_cannot_be_filed` |
| 8 | The same failure filed as three separate bugs | Each failure has a fingerprint stored as a Jira label / Azure DevOps tag; an open bug with it is linked instead | `tests/test_integrations.py::test_open_duplicate_is_linked_instead_of_filing_again` |
| 9 | Bugs promised "with logs and screenshots" arrive with 0 attachments | Screenshot, trace and console log are uploaded and linked | `test_new_bug_gets_evidence_attached` |
| 10 | Dashboard pass rate inflated or deflated by bad results | Pass rate uses only approved cases' latest results, and leaves out blocked results and failures a person confirmed as test, data or environment problems (shown as *Test problem*) | `tests/test_views.py::test_pass_rate_leaves_out_failures_confirmed_as_test_problems` |
| 11 | 17–28 seconds per one-page check | One browser per run, a fresh context per case, no AI calls while running; the 7-case demo run takes a few seconds when healthy | `tests/test_engine_browser.py` timings |
| 12 | Bug titles copy the test title | The title states the failed expectation, e.g. *Expected: the heading "Products" is visible - failed (TC-006)* | `test_bug_title_describes_the_failure_not_the_test` |
| 13 | Settings accept a full board URL where only the site is needed | URLs are validated and trimmed on save | `test_full_board_url_is_reduced_to_the_jira_site`, `test_only_admins_change_settings_and_secrets_stay_masked` |

## 🧪 The demo-shop gate

`demo_target` is a small shop with five bugs you can switch on:

| Bug | What breaks | Caught by |
|---|---|---|
| B1 | JavaScript error on the home page | *Home page loads without console errors* |
| B2 | Products heading misspelled *Prodcts* | *Sign in with valid credentials* (after its check is added) |
| B3 | Wrong password shows no error | *Sign in with a wrong password shows an error* |
| B4 | A 900 px banner makes phones scroll sideways | *Home page fits a 375 px phone screen* |
| B5 | Unknown pages answer 200 ("soft 404") | *Unknown page returns HTTP 404* |

The gate, run in CI on macOS, Windows and Linux:

- Healthy shop → **every** approved case passes (no false failures).
- Buggy shop → **exactly** the five matching cases fail, each with the right failure kind (no false passes, no extras).
- The exported pytest file gives the same answers when run on its own.
