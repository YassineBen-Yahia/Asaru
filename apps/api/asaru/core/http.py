"""HTTP helper: exponential backoff on 429 (and transient 5xx), max N retries."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable

import httpx

log = logging.getLogger("asaru.http")

RETRY_STATUS = {429, 500, 502, 503, 504}
DEFAULT_RATE_LIMIT_WAIT_S = 60.0  # a 429 that says nothing about when to come back


class ProviderError(RuntimeError):
    pass


class CloudNotAllowedError(RuntimeError):
    pass


class RateLimitedError(ProviderError):
    """The provider said « wait » (HTTP 429) and the caller asked not to: `retry_after_s` is the wait it announced."""

    def __init__(self, retry_after_s: float, detail: str = ""):
        super().__init__(f"Limite du fournisseur atteinte : attendre {retry_after_s:.0f} s. {detail}".strip())
        self.retry_after_s = retry_after_s


def _duration_s(value: str | None) -> float:
    """Groq reset durations such as '105ms', '7.66s', '1m26.4s', '2h3m' -> seconds (0 when absent)."""
    if not value:
        return 0.0
    try:
        return float(value)
    except ValueError:
        pass
    total = 0.0
    for number, unit in re.findall(r"([\d.]+)(ms|h|m|s)", value):
        total += float(number) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return total


def announced_wait_s(resp: httpx.Response) -> float:
    """How long a 429 asks to wait: Retry-After, else Groq's reset headers, else a default."""
    headers = resp.headers
    wait = _duration_s(headers.get("retry-after"))
    if not wait:
        wait = max(_duration_s(headers.get("x-ratelimit-reset-requests")),
                   _duration_s(headers.get("x-ratelimit-reset-tokens")))
    return wait or DEFAULT_RATE_LIMIT_WAIT_S


def request_with_retry(
    send: Callable[[], httpx.Response],
    max_retries: int = 4,
    backoff_base_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    wait_on_rate_limit: bool = True,
) -> httpx.Response:
    """Call `send()` and retry on 429/5xx with exponential backoff (honours Retry-After).

    With `wait_on_rate_limit=False`, a 429 raises `RateLimitedError` at once instead of sleeping, so the caller
    can send the request elsewhere (Groq → local model, `core/fallback.py`). 5xx and network errors still retry.
    """
    attempt = 0
    while True:
        try:
            resp = send()
        except (httpx.ConnectError, httpx.ReadTimeout) as exc:
            if attempt >= max_retries:
                raise ProviderError(f"Fournisseur injoignable : {exc}") from exc
            resp = None
        if resp is not None and resp.status_code == 429 and not wait_on_rate_limit:
            raise RateLimitedError(announced_wait_s(resp), resp.text[:200])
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
