import pytest
from django.urls import reverse

from anvil.core.models import Job, Secret
from anvil.planning.models import CaseStatus, TestCase, TestPlan

pytestmark = pytest.mark.django_db


@pytest.fixture
def plan(workspace):
    return TestPlan.objects.create(
        workspace=workspace, title="Shop", target_url="http://127.0.0.1:8765", status="ready"
    )


@pytest.fixture
def case(plan):
    return TestCase.objects.create(
        plan=plan,
        workspace=plan.workspace,
        key="TC-001",
        title="Home loads",
        expected_result="200",
        steps=[{"action": "goto", "url": "/"}, {"action": "assert", "check": "status_equals", "expected": 200}],
    )


def test_pages_require_sign_in(client):
    response = client.get(reverse("dashboard"))
    assert response.status_code == 302 and reverse("login") in response["Location"]


@pytest.mark.parametrize("name", ["dashboard", "plan_list", "run_list", "bugs", "knowledge", "activity", "settings"])
def test_every_main_page_renders_for_a_viewer(client_for, name, case):
    response = client_for("viewer").get(reverse(name))
    assert response.status_code == 200
    assert b"Forkable" in response.content


def test_viewer_cannot_create_plans(client_for):
    assert client_for("viewer").get(reverse("plan_new")).status_code == 403


def test_engineer_creates_plan_and_a_generation_job_is_queued(client_for, workspace):
    response = client_for("engineer").post(
        reverse("plan_new"),
        {
            "title": "Demo",
            "target_url": "127.0.0.1:8765/",
            "requirements_text": "- Users can sign in to the shop",
            "ground_on_live_page": "on",
        },
    )
    plan = TestPlan.objects.get(title="Demo")
    assert response.status_code == 302 and response["Location"] == plan.get_absolute_url()
    assert plan.target_url == "http://127.0.0.1:8765"
    assert plan.sources.get().text.startswith("- Users")
    assert Job.objects.get(kind="generate_plan").payload == {"plan_id": plan.pk}


def test_plan_detail_and_case_editor_render(client_for, case):
    client = client_for("viewer")
    assert client.get(case.plan.get_absolute_url()).status_code == 200
    page = client.get(case.get_absolute_url())
    assert page.status_code == 200 and b"Check the page status is 200" in page.content


def test_saving_a_case_relints_it_and_engineers_cannot_approve(client_for, case):
    client = client_for("engineer")
    response = client.post(
        case.get_absolute_url(),
        {
            "title": "Home loads",
            "category": "Smoke",
            "test_type": "positive",
            "priority": "high",
            "expected_result": "200",
            "steps": '[{"action": "goto", "url": "/"}]',
            "data_requirements": "[]",
            "requirement_refs": "",
            "preconditions": "",
            "clarification_question": "",
            "action": "approve",
        },
    )
    assert response.status_code == 302
    case.refresh_from_db()
    assert case.status == CaseStatus.DRAFT
    assert any(issue["code"] == "L001" for issue in case.lint)


def test_invalid_json_steps_show_an_error(client_for, case):
    response = client_for("engineer").post(
        case.get_absolute_url(),
        {
            "title": "x",
            "category": "Smoke",
            "test_type": "positive",
            "priority": "high",
            "expected_result": "y",
            "steps": "[{oops}]",
            "data_requirements": "[]",
            "action": "save",
        },
    )
    assert response.status_code == 200 and b"Not valid JSON" in response.content


def test_lead_approves_only_lint_clean_cases(client_for, case, plan):
    bad = TestCase.objects.create(
        plan=plan,
        workspace=plan.workspace,
        key="TC-002",
        title="No checks",
        expected_result="x",
        steps=[{"action": "goto", "url": "/"}],
    )
    client = client_for("lead")
    client.post(reverse("case_set_status", args=[case.pk, "approved"]))
    client.post(reverse("case_set_status", args=[bad.pk, "approved"]))
    case.refresh_from_db()
    bad.refresh_from_db()
    assert case.status == CaseStatus.APPROVED and case.approved_by.username == "lead"
    assert bad.status == CaseStatus.DRAFT


def test_editing_an_approved_case_sends_it_back_to_review(client_for, case, users):
    case.status = CaseStatus.APPROVED
    case.save()
    client_for("engineer").post(
        case.get_absolute_url(),
        {
            "title": "Home loads fast",
            "category": "Smoke",
            "test_type": "positive",
            "priority": "high",
            "expected_result": "200",
            "steps": '[{"action": "goto", "url": "/"}, '
            '{"action": "assert", "check": "status_equals", "expected": 200}]',
            "data_requirements": "[]",
            "action": "save",
        },
    )
    case.refresh_from_db()
    assert case.status == CaseStatus.DRAFT and case.title == "Home loads fast"


def test_run_needs_approved_cases(client_for, plan, case):
    response = client_for("engineer").post(reverse("run_plan", args=[plan.pk]), follow=True)
    assert b"Approve at least one case" in response.content
    case.status = CaseStatus.APPROVED
    case.save()
    response = client_for("engineer").post(reverse("run_plan", args=[plan.pk]))
    assert response.status_code == 302 and Job.objects.filter(kind="run_plan").count() == 1


def test_export_downloads_a_python_file(client_for, case):
    case.status = CaseStatus.APPROVED
    case.save()
    response = client_for("viewer").get(reverse("plan_export", args=[case.plan.pk]))
    assert response["Content-Disposition"].endswith('.py"')
    code = response.content.decode()
    compile(code, "export.py", "exec")
    assert "def test_tc_001_home_loads(session):" in code and "assert status(state) == 200" in code


def test_only_admins_change_settings_and_secrets_stay_masked(client_for, workspace):
    response = client_for("lead").post(
        reverse("settings"), {"section": "jira", "jira-jira_base_url": "https://x.atlassian.net"}
    )
    assert response.status_code == 302
    workspace.config.refresh_from_db()
    assert workspace.config.jira_base_url == ""

    admin = client_for("admin")
    admin.post(
        reverse("settings"),
        {
            "section": "jira",
            "jira-jira_base_url": "https://team.atlassian.net/jira/software/projects/KAN/boards",
            "jira-jira_email": "qa@example.com",
            "jira-jira_project_key": "kan",
            "jira-jira_bug_issue_type": "Bug",
            "jira-jira_testcase_issue_type": "Task",
        },
    )
    workspace.config.refresh_from_db()
    assert workspace.config.jira_base_url == "https://team.atlassian.net"
    assert workspace.config.jira_project_key == "KAN"

    admin.post(reverse("save_secret"), {"name": "jira_api_token", "value": "ATATT-very-secret-9999"})
    page = admin.get(reverse("settings")).content.decode()
    assert "very-secret" not in page and "••••9999" in page
    assert Secret.get_value(workspace, "jira_api_token") == "ATATT-very-secret-9999"


def test_blocked_model_cannot_be_saved(client_for, workspace):
    response = client_for("admin").post(
        reverse("settings"),
        {
            "section": "ai",
            "ai-ai_provider": "groq",
            "ai-ai_model": "qwen/qwen3-32b",
            "ai-azure_api_version": "2024-10-21",
            "ai-embedding_provider": "hashing",
        },
    )
    assert response.status_code == 200 and b"supply-chain policy" in response.content
    workspace.config.refresh_from_db()
    assert workspace.config.ai_provider == "rules"


def test_evidence_of_another_workspace_is_not_served(client_for, workspace):
    from anvil.core.models import Workspace, WorkspaceSettings
    from anvil.execution.models import Run

    other = Workspace.objects.create(name="Other", slug="other")
    WorkspaceSettings.objects.create(workspace=other)
    other_plan = TestPlan.objects.create(workspace=other, title="X", target_url="http://x.test")
    run = Run.objects.create(workspace=other, plan=other_plan, base_url="http://x.test")
    response = client_for("admin").get(reverse("evidence", args=[f"run-{run.pk}/TC-001/failure.png"]))
    assert response.status_code == 404


def test_evidence_path_cannot_climb_into_another_workspaces_run(client_for, workspace, settings, tmp_path):
    from anvil.core.models import Workspace, WorkspaceSettings
    from anvil.execution.models import Run

    settings.MEDIA_ROOT = tmp_path
    mine_plan = TestPlan.objects.create(workspace=workspace, title="Mine", target_url="http://mine.test")
    mine = Run.objects.create(workspace=workspace, plan=mine_plan, base_url="http://mine.test")
    other = Workspace.objects.create(name="Other", slug="other")
    WorkspaceSettings.objects.create(workspace=other)
    other_plan = TestPlan.objects.create(workspace=other, title="X", target_url="http://x.test")
    theirs = Run.objects.create(workspace=other, plan=other_plan, base_url="http://x.test")
    for run in (mine, theirs):
        folder = tmp_path / "evidence" / f"run-{run.pk}" / "TC-001"
        folder.mkdir(parents=True)
        (folder / "failure.png").write_bytes(b"\x89PNG secret of run %d" % run.pk)

    client = client_for("admin")
    assert client.get(f"/evidence/run-{mine.pk}/TC-001/failure.png").status_code == 200
    for sneaky in (
        f"/evidence/run-{mine.pk}/../run-{theirs.pk}/TC-001/failure.png",
        f"/evidence/run-{mine.pk}/%2E%2E/run-{theirs.pk}/TC-001/failure.png",
        f"/evidence/run-{mine.pk}/TC-001/../../run-{theirs.pk}/TC-001/failure.png",
    ):
        response = client.get(sneaky)
        assert response.status_code == 404, sneaky


@pytest.mark.parametrize("next_url", ["https://evil.example/phish", "//evil.example/phish", "javascript:alert(1)"])
def test_forms_never_redirect_off_site(client_for, workspace, next_url):
    client = client_for("viewer")
    response = client.post(reverse("switch_workspace"), {"workspace": workspace.pk, "next": next_url})
    assert response.status_code == 302 and response["Location"] == reverse("dashboard")


def test_forms_still_return_to_a_page_on_this_site(client_for, workspace):
    response = client_for("viewer").post(reverse("switch_workspace"), {"workspace": workspace.pk, "next": "/runs/"})
    assert response.status_code == 302 and response["Location"] == "/runs/"


def test_one_approved_case_can_run_on_its_own_with_its_session_kept(client_for, plan, case):
    from anvil.execution.models import Run

    other = TestCase.objects.create(plan=plan, workspace=plan.workspace, key="TC-002", title="Other", steps=case.steps)
    TestCase.objects.filter(pk__in=[case.pk, other.pk]).update(status=CaseStatus.APPROVED)
    client = client_for("engineer")
    response = client.post(reverse("run_plan", args=[plan.pk]), {"case": case.pk, "keep_session": "1"})
    run = Run.objects.get()
    assert response.status_code == 302 and response["Location"] == run.get_absolute_url()
    assert run.case_keys == ["TC-001"] and run.keep_session is True
    Run.objects.filter(pk=run.pk).update(status="finished")  # "Run again" shows once the run is over
    page = client.get(run.get_absolute_url()).content.decode()
    assert "only TC-001" in page and f'name="case" value="{case.pk}"' in page  # "Run again" repeats just this case


def test_a_case_that_is_not_approved_cannot_run_on_its_own(client_for, plan, case):
    from anvil.execution.models import Run

    response = client_for("engineer").post(reverse("run_plan", args=[plan.pk]), {"case": case.pk})
    assert response.status_code == 302 and not Run.objects.exists()


def test_a_full_run_still_covers_every_approved_case(client_for, plan, case):
    from anvil.execution.models import Run

    TestCase.objects.filter(pk=case.pk).update(status=CaseStatus.APPROVED)
    client_for("engineer").post(reverse("run_plan", args=[plan.pk]))
    run = Run.objects.get()
    assert run.case_keys == [] and run.keep_session is False


def test_pass_rate_leaves_out_failures_confirmed_as_test_problems(client_for, plan, case):
    from anvil.execution.models import CaseResult, Cause, Run, pass_rate

    other = TestCase.objects.create(plan=plan, workspace=plan.workspace, key="TC-002", title="Other", steps=case.steps)
    TestCase.objects.filter(pk__in=[case.pk, other.pk]).update(status=CaseStatus.APPROVED)
    run = Run.objects.create(workspace=plan.workspace, plan=plan, base_url=plan.target_url, status="finished")
    CaseResult.objects.create(run=run, case=case, status="passed")
    bad_test = CaseResult.objects.create(run=run, case=other, status="failed")

    assert client_for("viewer").get(reverse("dashboard")).context["pass_rate"] == 50  # unreviewed failure counts
    bad_test.confirmed_cause = Cause.TEST_ISSUE
    bad_test.save()
    dashboard = client_for("viewer").get(reverse("dashboard"))
    assert dashboard.context["pass_rate"] == 100
    assert dashboard.context["chart"]["results"]["Test problem"] == 1
    assert client_for("viewer").get(run.get_absolute_url()).context["pass_rate"] == 100
    assert pass_rate([("failed", Cause.PRODUCT_BUG), ("passed", "")]) == 50
    assert pass_rate([("blocked", ""), ("error", "")]) is None


def test_pages_send_a_content_security_policy_without_inline_scripts(client_for):
    response = client_for("viewer").get(reverse("dashboard"))
    policy = response["Content-Security-Policy"]
    assert "script-src 'self'" in policy and "'unsafe-inline'" not in policy.split("script-src")[1].split(";")[0]
    assert "frame-ancestors 'none'" in policy and "object-src 'none'" in policy
    html = response.content.decode()
    assert " onchange=" not in html and " onclick=" not in html
    assert "<script>" not in html  # every script is a file; the chart data block is JSON, not code


def test_settings_offer_azure_openai_as_the_microsoft_foundry_option(client_for):
    page = client_for("admin").get(reverse("settings")).content.decode()
    assert "Azure OpenAI (Microsoft Foundry)" in page
