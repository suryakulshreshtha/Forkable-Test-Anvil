"""Build engine options from Django settings and workspace settings."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings

from anvil.core.urlnorm import host_of
from anvil.execution.engine import EngineOptions
from config.settings import AnvilSettings


def engine_options(
    workspace,
    base_url: str,
    evidence_dir: Path,
    *,
    headless: bool | None = None,
    channel: str | None = None,
    keep_session: bool = False,
) -> EngineOptions:
    cfg: AnvilSettings = settings.ANVIL
    allowed = set(workspace.config.allowed_hosts()) | {host_of(base_url)}
    return EngineOptions(
        base_url=base_url,
        evidence_dir=evidence_dir,
        headless=cfg["HEADLESS"] if headless is None else headless,
        channel=cfg["BROWSER_CHANNEL"] if channel is None else channel,
        action_timeout_ms=cfg["ACTION_TIMEOUT_MS"],
        assert_timeout_ms=cfg["ASSERT_TIMEOUT_MS"],
        navigation_timeout_ms=cfg["NAVIGATION_TIMEOUT_MS"],
        trace_on_failure=cfg["TRACE_ON_FAILURE"],
        trace_with_secrets=cfg["TRACE_WITH_SECRETS"],
        video_on_failure=cfg["VIDEO_ON_FAILURE"],
        allowed_hosts=allowed,
        keep_session=keep_session,
    )
