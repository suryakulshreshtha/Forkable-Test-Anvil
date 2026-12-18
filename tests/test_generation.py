from unittest import mock

import pytest

from anvil.ai import linter, rules_engine
from anvil.core.models import Job
from anvil.planning import services
from anvil.planning.models import CaseStatus, PlanStatus, RequirementSource, TestPlan

HOME = """- banner:
  - navigation "Main":
    - link "Sign in":
      - /url: /login
- main:
  - heading "Welcome" [level=1]"""
LOGIN = """- main:
  - heading "Sign in" [level=1]
  - textbox "Username"
  - textbox "Password"
  - button "Sign in\""""

REQUIREMENTS = """Story: shoppers sign in
Acceptance criteria:
- A signed-in shopper sees the product list
- Five failed sign-in attempts lock the account for 15 minutes
"""


def pages(base="https://shop.example.com"):
    return [
        rules_engine.PageInfo(url=f"{base}/", status=200, title="Shop", nodes=rules_engine.parse_aria_snapshot(HOME)),
        rules_engine.PageInfo(
            url=f"{base}/login", status=200, title="Sign in", nodes=rules_engine.parse_aria_snapshot(LOGIN)
        ),
    ]


def test_aria_snapshot_parsing_keeps_roles_names_and_links():
    nodes = rules_engine.parse_aria_snapshot(HOME)
    link = next(n for n in nodes if n.role == "link")
    assert (link.name, link.url) == ("Sign in", "/login")
    assert any(n.role == "main" for n in nodes)


def test_rules_engine_covers_health_errors_https_login_and_requirements():
    result = rules_engine.generate("https://shop.example.com", pages(), REQUIREMENTS)
    titles = [c["title"] for c in result["cases"]]
    assert "Unknown page returns HTTP 404" in titles
    assert "HTTP address redirects to HTTPS" in titles
    assert "Sign in with valid credentials" in titles
    assert "A signed-in shopper sees the product list" in titles
    redirect = next(c for c in result["cases"] if c["title"] == "HTTP address redirects to HTTPS")
    assert redirect["test_type"] == "positive", "a redirect test is positive: the redirect is expected"


def test_every_case_the_rules_engine_marks_ready_passes_the_linter():
    result = rules_engine.generate("https://shop.example.com", pages(), REQUIREMENTS)
    for case in result["cases"]:
        if case["needs_clarification"]:
            assert case["clarification_question"]
            continue
        assert not linter.has_errors(linter.lint_case(case)), case["title"]


def test_unknown_success_criteria_are_asked_not_guessed():
    result = rules_engine.generate("https://shop.example.com", pages(), "")
    login = next(c for c in result["cases"] if c["title"] == "Sign in with valid credentials")
    assert login["needs_clarification"] is True
    assert not any(s["action"] == "assert" for s in login["steps"])
    assert {"key": "password", "secret": True, "description": "Password for that account"} in login["data_requirements"]


@pytest.mark.django_db
def test_generate_job_stores_cases_with_lint_and_status(workspace):
    plan = TestPlan.objects.create(workspace=workspace, title="Shop", target_url="https://shop.example.com")
    RequirementSource.objects.create(plan=plan, kind="manual", text=REQUIREMENTS)
    probe = [
        {"url": p.url, "status": 200, "title": p.title, "snapshot": snap, "error": ""}
        for p, snap in zip(pages(), [HOME, LOGIN], strict=True)
    ]
    with mock.patch.object(services, "probe_pages", return_value=probe):
        services.handle_generate(Job(payload={"plan_id": plan.pk}))
    plan.refresh_from_db()
    assert plan.status == PlanStatus.READY and plan.generator_label == "Built-in rules"
    cases = list(plan.cases.order_by("key"))
    assert cases[0].key == "TC-001" and len(cases) >= 9
    clarify = [c for c in cases if c.status == CaseStatus.NEEDS_CLARIFICATION]
    assert clarify and all(c.clarification_question for c in clarify)
    assert all(c.status != CaseStatus.APPROVED for c in cases), "nothing is approved without a person"


@pytest.mark.django_db
def test_generate_job_records_failure(workspace):
    workspace.config.ai_provider = "openai"
    workspace.config.ai_model = "gpt-4.1"
    workspace.config.save()
    plan = TestPlan.objects.create(
        workspace=workspace, title="Shop", target_url="https://shop.example.com", ground_on_live_page=False
    )
    with pytest.raises(Exception, match="API key"):
        services.handle_generate(Job(payload={"plan_id": plan.pk}))
    plan.refresh_from_db()
    assert plan.status == PlanStatus.FAILED and "API key" in plan.generation_error


@pytest.mark.django_db
def test_ai_reply_with_bad_steps_is_repaired_once(workspace, monkeypatch):
    workspace.config.ai_provider = "openai"
    workspace.config.ai_model = "gpt-4.1"
    workspace.config.save()
    plan = TestPlan.objects.create(
        workspace=workspace, title="Shop", target_url="https://shop.example.com", ground_on_live_page=False
    )
    bad = {"cases": [{"title": "x", "expected_result": "y", "steps": [{"action": "click", "target": "the button"}]}]}
    good = {
        "cases": [
            {
                "title": "x",
                "expected_result": "y",
                "steps": [
                    {"action": "goto", "url": "/"},
                    {"action": "assert", "check": "status_equals", "expected": 200},
                ],
            }
        ]
    }
    replies = iter([bad, good])
    monkeypatch.setattr(
        "anvil.ai.providers.OpenAICompatibleClient.complete_json", lambda self, s, u, **k: next(replies)
    )
    result, label = services.generate_for_plan(plan)
    assert result is good and label == "OpenAI gpt-4.1"
