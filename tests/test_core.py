import pytest
from cryptography.fernet import Fernet
from django.test import override_settings

from anvil.core import queue, vault
from anvil.core.models import Job, JobStatus, Secret
from anvil.planning.models import TestDataItem, TestPlan


def test_secrets_are_encrypted_at_rest(workspace):
    Secret.put(workspace, "openai_api_key", "sk-live-1234567890abcd")
    stored = Secret.objects.get(workspace=workspace)
    assert "sk-live" not in stored.token
    assert stored.display == "••••abcd"
    assert Secret.get_value(workspace, "openai_api_key") == "sk-live-1234567890abcd"


def test_wrong_vault_key_gives_a_clear_error(workspace, settings):
    Secret.put(workspace, "jira_api_token", "token-123456789")
    vault._fernet.cache_clear()
    try:
        with override_settings(ANVIL={**settings.ANVIL, "VAULT_KEY": Fernet.generate_key().decode()}):
            vault._fernet.cache_clear()
            with pytest.raises(vault.VaultError, match="ANVIL_VAULT_KEY"):
                Secret.get_value(workspace, "jira_api_token")
    finally:
        vault._fernet.cache_clear()


def test_secret_test_data_is_encrypted(workspace):
    plan = TestPlan.objects.create(workspace=workspace, title="P", target_url="http://127.0.0.1:1")
    item = TestDataItem(plan=plan, key="password")
    item.set_value("s3cret-value", secret=True)
    item.save()
    item.refresh_from_db()
    assert item.plain_value == "" and "s3cret" not in item.secret_token
    assert item.value == "s3cret-value" and item.display_value == "••••"
    assert plan.data_values() == ({"password": "s3cret-value"}, {"password"})


def test_a_job_can_only_be_claimed_once(workspace):
    job = queue.enqueue("noop", {}, workspace)
    first = queue.claim_next("worker-a:1")
    second = queue.claim_next("worker-b:2")
    assert first.pk == job.pk and first.status == JobStatus.RUNNING and second is None


def test_failed_job_is_marked_and_worker_survives(workspace):
    @queue.register("explode")
    def explode(job):
        raise RuntimeError("boom")

    @queue.register("fine")
    def fine(job):
        Job.objects.filter(pk=job.pk).update(error="handled")

    queue.enqueue("explode", {}, workspace)
    queue.enqueue("fine", {}, workspace)
    processed = queue.work("w:1", burst=True)
    assert processed == 2
    statuses = dict(Job.objects.values_list("kind", "status"))
    assert statuses == {"explode": JobStatus.FAILED, "fine": JobStatus.DONE}
    assert "boom" in Job.objects.get(kind="explode").error


def test_failed_job_is_retried_when_attempts_remain(workspace):
    calls = []

    @queue.register("flaky")
    def flaky(job):
        calls.append(job.attempts)
        if len(calls) == 1:
            raise RuntimeError("first try fails")

    queue.enqueue("flaky", {}, workspace, max_attempts=2)
    queue.work("w:1", burst=True)
    assert calls == [1, 2]
    assert Job.objects.get(kind="flaky").status == JobStatus.DONE
