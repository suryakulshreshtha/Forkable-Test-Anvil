"""Generate a test plan and its cases (background job ``generate_plan``)."""

from __future__ import annotations

import logging
import re
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from anvil.ai import linter, prompts, rules_engine
from anvil.ai.providers import ProviderError, build_client, config_for_workspace
from anvil.ai.schema import normalize_data_requirements
from anvil.core.activity import log_activity
from anvil.core.models import Job
from anvil.core.queue import register
from anvil.planning.models import CaseStatus, PlanStatus, TestCase, TestPlan

log = logging.getLogger(__name__)

_SIGN_IN_LINK = re.compile(r"\b(sign|log)\s*-?\s*in\b|\blogin\b", re.I)
CATEGORIES_MAX = 60


# ------------------------------------------------------------------ lint
def lint_and_store(case: TestCase) -> list[dict]:
    issues = [issue.as_dict() for issue in linter.lint_case(_case_dict(case))]
    case.lint = issues
    return issues


def _case_dict(case: TestCase) -> dict:
    return {
        "steps": case.steps,
        "data_requirements": case.data_requirements,
        "expected_result": case.expected_result,
        "test_type": case.test_type,
    }


def next_case_key(plan: TestPlan) -> str:
    numbers = [int(k[3:]) for k in plan.cases.values_list("key", flat=True) if re.fullmatch(r"TC-\d+", k)]
    return f"TC-{(max(numbers) + 1) if numbers else 1:03d}"


# --------------------------------------------------------- apply results
@transaction.atomic
def apply_generated(plan: TestPlan, result: dict, origin: str) -> list[TestCase]:
    plan_fields = result.get("plan") or {}
    for name in ("objective", "scope", "out_of_scope", "approach", "risks"):
        value = plan_fields.get(name)
        if isinstance(value, str) and value.strip():
            setattr(plan, name, value.strip()[:5000])
    limit = settings.ANVIL["MAX_CASES_PER_PLAN"]
    created: list[TestCase] = []
    start = plan.cases.count()
    for offset, raw in enumerate((result.get("cases") or [])[:limit], start=1):
        if not isinstance(raw, dict):
            continue
        case = TestCase(
            plan=plan,
            workspace=plan.workspace,
            key=f"TC-{start + offset:03d}",
            title=str(raw.get("title") or "Untitled case")[:300],
            category=str(raw.get("category") or "Functional")[:CATEGORIES_MAX],
            test_type="negative" if raw.get("test_type") == "negative" else "positive",
            priority=str(raw.get("priority")) if raw.get("priority") in {"high", "medium", "low"} else "medium",
            preconditions=str(raw.get("preconditions") or "")[:2000],
            requirement_refs=[str(r)[:200] for r in (raw.get("requirement_refs") or [])][:10],
            data_requirements=normalize_data_requirements(raw.get("data_requirements")),
            steps=raw.get("steps") if isinstance(raw.get("steps"), list) else [],
            expected_result=str(raw.get("expected_result") or "")[:2000],
            origin=origin,
        )
        lint_and_store(case)
        if raw.get("needs_clarification"):
            case.status = CaseStatus.NEEDS_CLARIFICATION
            case.clarification_question = str(raw.get("clarification_question") or "")[:1000] or (
                "The generator could not tell what correct behaviour looks like. Add the missing checks."
            )
        else:
            case.status = CaseStatus.DRAFT
        case.save()
        created.append(case)
    plan.save()
    return created


# ------------------------------------------------------------ the job
@register("generate_plan")
def handle_generate(job: Job) -> None:
    plan = TestPlan.objects.select_related("workspace__config").get(pk=job.payload["plan_id"])
    try:
        result, label = generate_for_plan(plan)
        apply_generated(plan, result, origin="rules" if label.startswith("Built-in") else "ai")
        plan.generator_label = label
        plan.status = PlanStatus.READY
        plan.generation_error = ""
        plan.save(update_fields=["generator_label", "status", "generation_error", "updated_at"])
        log_activity(
            plan.workspace,
            plan.created_by,
            "plan.generated",
            f"Generated {plan.cases.count()} cases for '{plan.title}' with {label}",
            plan,
        )
    except Exception as exc:
        plan.status = PlanStatus.FAILED
        plan.generation_error = str(exc)[:4000]
        plan.save(update_fields=["status", "generation_error", "updated_at"])
        log_activity(
            plan.workspace, plan.created_by, "plan.failed", f"Generation failed for '{plan.title}': {exc}", plan
        )
        raise


def generate_for_plan(plan: TestPlan) -> tuple[dict, str]:
    workspace = plan.workspace
    requirements = "\n\n".join(
        f"[{s.get_kind_display()} {s.reference}] {s.title}\n{s.text}".strip() for s in plan.sources.all()
    )
    pages = probe_pages(plan) if plan.ground_on_live_page else []

    provider = workspace.config.ai_provider
    if provider == "rules":
        page_infos = [
            rules_engine.PageInfo(
                url=p["url"],
                status=p["status"],
                title=p["title"],
                nodes=rules_engine.parse_aria_snapshot(p["snapshot"]),
            )
            for p in pages
            if not p.get("error")
        ]
        return rules_engine.generate(plan.target_url, page_infos, requirements), "Built-in rules"

    from anvil.knowledge.services import search as kb_search

    knowledge = [hit.text for hit in kb_search(workspace, f"{plan.title}\n{plan.instructions}\n{requirements}", 4)]
    snapshot = "\n\n".join(f"# Page {p['url']}\n{p['snapshot']}" for p in pages if p.get("snapshot"))
    config = config_for_workspace(workspace)
    client = build_client(config)
    system = prompts.system_prompt()
    user = prompts.user_prompt(
        base_url=plan.target_url,
        requirements=requirements,
        instructions=plan.instructions,
        knowledge=knowledge,
        page_snapshot=snapshot,
        max_cases=settings.ANVIL["MAX_CASES_PER_PLAN"],
    )
    reply = client.complete_json(system, user)
    problems = _shape_problems(reply)
    if problems:
        reply = client.complete_json(system, user + "\n\n" + prompts.repair_prompt(reply, problems))
        problems = _shape_problems(reply)
        if problems:
            raise ProviderError("The AI reply was still invalid after one retry: " + "; ".join(problems[:5]))
    return reply, f"{client.label} {config.model}"


def _shape_problems(reply: dict) -> list[str]:
    problems: list[str] = []
    if not isinstance(reply.get("cases"), list) or not reply["cases"]:
        return ["'cases' must be a non-empty list"]
    for number, case in enumerate(reply["cases"], start=1):
        if not isinstance(case, dict):
            problems.append(f"case {number} is not an object")
            continue
        for issue in linter.lint_case(case):
            if issue.code == "L000":
                problems.append(f"case {number} ({case.get('title', '')[:60]}): {issue.message}")
    return problems


# ---------------------------------------------------------- page probing
def probe_pages(plan: TestPlan) -> list[dict]:
    """Open the target page (and a linked sign-in page) to ground locators."""
    from anvil.execution.engine import Engine
    from anvil.execution.options import engine_options
    from anvil.execution.threads import call_in_thread

    def work() -> list[dict]:
        options = engine_options(plan.workspace, plan.target_url, Path(tempfile.mkdtemp(prefix="anvil-probe-")))
        found: list[dict] = []
        with Engine(options) as engine:
            home = engine.probe(plan.target_url)
            found.append(home)
            for node in rules_engine.parse_aria_snapshot(home.get("snapshot", "")):
                if node.role == "link" and _SIGN_IN_LINK.search(node.name) and node.url:
                    target = urljoin(plan.target_url.rstrip("/") + "/", node.url)
                    if urlparse(target).netloc == urlparse(plan.target_url).netloc and target != home["url"]:
                        found.append(engine.probe(target))
                    break
        return found

    try:
        return call_in_thread(work)
    except Exception as exc:
        log.warning("Could not probe %s: %s", plan.target_url, exc)
        return [{"url": plan.target_url, "status": None, "title": "", "snapshot": "", "error": str(exc)}]


def approve_case(case: TestCase, user) -> bool:
    lint_and_store(case)
    if case.lint_errors:
        case.save(update_fields=["lint", "updated_at"])
        return False
    case.status = CaseStatus.APPROVED
    case.approved_by = user
    case.approved_at = timezone.now()
    case.clarification_question = ""
    case.save()
    return True
