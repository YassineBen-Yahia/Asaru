"""HTTP helper: exponential backoff on 429 (and transient 5xx), max N retries."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import httpx

log = logging.getLogger("asaru.http")

RETRY_STATUS = {429, 500, 502, 503, 504}


class ProviderError(RuntimeError):
    pass


class CloudNotAllowedError(RuntimeError):
    pass


def request_with_retry(
    send: Callable[[], httpx.Response],
    max_retries: int = 4,
    backoff_base_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> httpx.Response:
    """Call `send()` and retry on 429/5xx with exponential backoff (honours Retry-After)."""
    attempt = 0
    while True:
        try:
            resp = send()
        except (httpx.ConnectError, httpx.ReadTimeout) as exc:
            if attempt >= max_retries:
                raise ProviderError(f"Fournisseur injoignable : {exc}") from exc
            resp = None
        if resp is not None and resp.status_code not in RETRY_STATUS:
            if resp.status_code >= 400:
                raise ProviderError(f"Erreur HTTP {resp.status_code} : {resp.text[:500]}")
            return resp
        if attempt >= max_retries:
            status = resp.status_code if resp is not None else "réseau"
            raise ProviderError(f"Abandon après {max_retries} nouvelles tentatives ({status}).")
        delay = backoff_base_s * (2**attempt)
        if resp is not None and resp.headers.get("retry-after"):
            try:
                delay = max(delay, float(resp.headers["retry-after"]))
            except ValueError:
                pass
        log.warning("Limite ou erreur temporaire, nouvelle tentative dans %.1f s", delay)
        sleep(delay)
        attempt += 1
