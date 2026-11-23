"""Several machines serving the same model (distributed computing, docs/calcul-reparti.md).

Without `distributed.workers` for a provider and role, `post()` is the single-endpoint call it always was.
With machines, one pool shared by the whole process gives each call to a free machine:

- a machine takes `parallel` calls at once (1 by default: one GPU, one request), so two analyses or the
  parallel batches of one module queue for a GPU instead of piling onto the same one;
- the first machine of the list is preferred when several are free (put the fastest first);
- a machine that fails (off, unreachable, error, model missing) is skipped for `cooldown_s` and the call
  goes to the next one; when every machine failed, the round starts again after a backoff, `max_retries`
  times, then the call fails with every machine's error.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from asaru.core.config import Settings, WorkerCfg
from asaru.core.http import RETRY_STATUS, ProviderError, request_with_retry

log = logging.getLogger("asaru.workers")


@dataclass
class Machine:
    url: str
    label: str
    capacity: int = 1
    busy: int = 0
    down_until: float = 0.0
    calls: int = 0
    failures: int = 0
    seconds: float = 0.0
    last_error: str = ""


class WorkerPool:
    """Which machine is free, which one is down. Thread-safe; one instance (`POOL`) per process."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._cond = threading.Condition()
        self._machines: dict[str, Machine] = {}
        self._clock = clock

    def register(self, workers: list[WorkerCfg]) -> list[str]:
        with self._cond:
            for w in workers:
                machine = self._machines.setdefault(w.url, Machine(url=w.url, label=w.label))
                machine.capacity, machine.label = w.parallel, w.label
            self._cond.notify_all()
        return list(dict.fromkeys(w.url for w in workers))  # a machine listed twice is still one machine

    def acquire(self, urls: list[str], exclude: set[str] | frozenset[str] = frozenset(),
                wait_s: float | None = None) -> str:
        """Block until one of `urls` (minus `exclude`) has a free slot; return it, its slot taken.

        Machines in cooldown are left out unless all the candidates are, so a lone machine is always retried."""
        deadline = None if wait_s is None else self._clock() + wait_s
        with self._cond:
            while True:
                now = self._clock()
                candidates = [self._machines[u] for u in urls if u not in exclude]
                if not candidates:
                    raise ValueError("Aucune machine candidate.")
                up = [m for m in candidates if m.down_until <= now] or candidates
                free = [m for m in up if m.busy < m.capacity]
                if free:
                    # The least loaded, then the first in the list (the preferred machine).
                    machine = min(free, key=lambda m: (m.busy / m.capacity, urls.index(m.url)))
                    machine.busy += 1
                    return machine.url
                if deadline is not None and now >= deadline:
                    raise TimeoutError("Toutes les machines sont occupées.")
                self._cond.wait(timeout=0.5)

    def release(self, url: str, *, ok: bool, seconds: float, error: str = "", cooldown_s: float = 0.0) -> None:
        with self._cond:
            machine = self._machines[url]
            machine.busy = max(0, machine.busy - 1)
            machine.calls += 1
            machine.seconds += seconds
            if ok:
                machine.down_until = 0.0
            else:
                machine.failures += 1
                machine.last_error = error[:300]
                machine.down_until = self._clock() + cooldown_s
            self._cond.notify_all()

    def label(self, url: str) -> str:
        with self._cond:
            return self._machines[url].label if url in self._machines else url

    def snapshot(self) -> dict[str, dict]:
        """Per machine: calls, failures, busy seconds (for `scripts/bench_distributed.py`)."""
        with self._cond:
            return {m.url: {"machine": m.label, "appels": m.calls, "echecs": m.failures,
                            "secondes": round(m.seconds, 3), "derniere_erreur": m.last_error}
                    for m in self._machines.values()}

    def reset(self) -> None:
        with self._cond:
            self._machines.clear()


POOL = WorkerPool()


def post(settings: Settings, provider: str, role: str, path: str, body: dict, headers: dict,
         pool: WorkerPool | None = None, sleep: Callable[[float], None] = time.sleep,
         wait_on_rate_limit: bool = True) -> httpx.Response:
    """POST `path` (e.g. "/chat/completions") to the provider: to its single endpoint, or to a free machine.

    `wait_on_rate_limit=False` (single endpoint, i.e. Groq): a 429 raises `RateLimitedError` instead of sleeping,
    so the caller can send the request to the local model (`core/fallback.py`)."""
    http = settings.http
    workers = settings.workers(provider, role)
    if not workers:  # one machine: the call as it always was
        url = settings.endpoints[provider].rstrip("/") + path
        with httpx.Client(timeout=http.timeout_s) as client:
            return request_with_retry(lambda: client.post(url, json=body, headers=headers),
                                      max_retries=http.max_retries, backoff_base_s=http.backoff_base_s, sleep=sleep,
                                      wait_on_rate_limit=wait_on_rate_limit)

    pool = pool or POOL
    urls = pool.register(workers)
    timeout = httpx.Timeout(http.timeout_s, connect=http.connect_timeout_s)
    cooldown = settings.distributed.cooldown_s
    tried: set[str] = set()
    errors: dict[str, tuple[str, str, bool]] = {}  # url -> (machine, error, worth retrying)
    rounds = 0
    while True:
        url = pool.acquire(urls, exclude=tried)
        label = pool.label(url)
        t0 = time.perf_counter()
        error, retryable = "", True
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url.rstrip("/") + path, json=body, headers=headers)
            if resp.status_code in RETRY_STATUS:
                error = f"HTTP {resp.status_code} : {resp.text[:200]}"
            elif resp.status_code >= 400:
                # The request itself may be wrong, or only this machine (a model not pulled there: 404).
                error, retryable = f"HTTP {resp.status_code} : {resp.text[:200]}", False
        except httpx.TransportError as exc:  # off, unreachable, connection cut, too slow
            error = f"{type(exc).__name__} : {exc}" if str(exc) else type(exc).__name__
        except BaseException as exc:  # anything else (a malformed address…): free the slot, then fail
            pool.release(url, ok=False, seconds=time.perf_counter() - t0, error=repr(exc), cooldown_s=cooldown)
            raise
        seconds = time.perf_counter() - t0
        if not error:
            pool.release(url, ok=True, seconds=seconds)
            log.info("%s/%s -> %s : %.1f s", provider, role, label, seconds)
            return resp
        pool.release(url, ok=False, seconds=seconds, error=error, cooldown_s=cooldown)
        log.warning("%s/%s -> %s : échec en %.1f s (%s)", provider, role, label, seconds, error)
        tried.add(url)
        errors[url] = (label, error, retryable)
        if len(tried) < len(urls):
            continue  # the next machine, at once
        if not any(r for _, _, r in errors.values()) or rounds >= http.max_retries:
            detail = " ; ".join(f"{name} : {err}" for name, err, _ in errors.values())
            raise ProviderError(f"Aucune machine n'a répondu ({provider}/{role}) : {detail}")
        delay = http.backoff_base_s * (2 ** rounds)
        log.warning("Aucune machine n'a répondu (%s/%s) : nouvel essai dans %.1f s.", provider, role, delay)
        sleep(delay)
        rounds += 1
        tried.clear()
        errors.clear()
