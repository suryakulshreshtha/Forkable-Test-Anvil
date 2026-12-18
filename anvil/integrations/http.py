"""Shared HTTP helper for Jira and Azure DevOps: timeouts, polite retries, clear errors."""

from __future__ import annotations

import time

import requests
from django.conf import settings

from anvil.core.logging import mask_secrets

RETRY_STATUSES = {429, 502, 503, 504}


class IntegrationError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def request(session: requests.Session, method: str, url: str, *, service: str, retries: int = 3, **kwargs):
    kwargs.setdefault("timeout", settings.ANVIL["HTTP_TIMEOUT_SECONDS"])
    attempt = 0
    while True:
        attempt += 1
        try:
            response = session.request(method, url, **kwargs)
        except requests.RequestException as exc:
            if attempt <= retries:
                time.sleep(min(2**attempt, 10))
                continue
            raise IntegrationError(f"Could not reach {service}: {mask_secrets(str(exc))}") from exc
        if response.status_code in RETRY_STATUSES and attempt <= retries:
            wait = response.headers.get("Retry-After", "")
            time.sleep(min(float(wait) if wait.replace(".", "", 1).isdigit() else 2**attempt, 30))
            continue
        if response.status_code >= 400:
            raise IntegrationError(_explain(service, response), response.status_code)
        return response


def _explain(service: str, response: requests.Response) -> str:
    hints = {
        401: "The email/token or PAT was rejected. Check them in Settings.",
        403: "The account is signed in but lacks permission for this action.",
        404: "Not found. Check the site URL, project key or ID.",
        410: "This API was removed by the vendor.",
    }
    body = mask_secrets(response.text[:400]).replace("\n", " ")
    hint = hints.get(response.status_code, "")
    return f"{service} returned HTTP {response.status_code}. {hint} Details: {body}".strip()
