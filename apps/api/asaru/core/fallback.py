"""Groq first; when Groq says « wait », the local model (Ollama) answers instead: no waiting.

`fallback.provider: ollama` in settings.yaml. For the LLM and the vision, a Groq call is sent without waiting on a
rate limit. If Groq answers 429 (per-minute or per-day limit), the call goes at once to the local model of the same
role (`models.ollama.llm` / `models.ollama.vision`), and Groq is left alone for the wait it announced
(Retry-After, or its reset headers): until then, every LLM and vision call of the process goes straight to the
local model. Both roles share that pause, since they use the same Groq model and so the same quota.

If the local model cannot answer (Ollama off, model not pulled), the call waits for Groq as it always did: a
missing fallback never fails an analysis. Which model answered is recorded (`used`), so the passport names both.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import TypeVar

import httpx

from asaru.core.config import Settings
from asaru.core.http import ProviderError, RateLimitedError

log = logging.getLogger("asaru.fallback")
R = TypeVar("R")

_LOCK = threading.Lock()
_PAUSED_UNTIL: dict[tuple[str, str], float] = {}  # (provider, model) -> monotonic time Groq may be asked again
_READY: dict[tuple[str, str], tuple[float, bool]] = {}  # (url, model) -> (checked at, ready)
READY_TTL_S = 60.0


def paused_for(provider: str, model: str, clock: Callable[[], float] = time.monotonic) -> float:
    """Seconds left before `provider` may be asked again (0 = ask it)."""
    with _LOCK:
        return max(0.0, _PAUSED_UNTIL.get((provider, model), 0.0) - clock())


def pause(provider: str, model: str, seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
    with _LOCK:
        until = clock() + seconds
        _PAUSED_UNTIL[(provider, model)] = max(until, _PAUSED_UNTIL.get((provider, model), 0.0))


def reset() -> None:
    with _LOCK:
        _PAUSED_UNTIL.clear()
        _READY.clear()


def local_ready(settings: Settings, provider: str, model: str, clock: Callable[[], float] = time.monotonic) -> bool:
    """Does the local server answer and hold `model`? Checked in 3 s at most, remembered READY_TTL_S seconds.

    With distributed machines for this provider, the pool already skips a failing machine: assume ready."""
    if any(settings.workers(provider, role) for role in ("llm", "vision")):
        return True
    base = settings.endpoints.get(provider, "").rstrip("/")
    key = (base, model)
    with _LOCK:
        checked = _READY.get(key)
        if checked and clock() - checked[0] < READY_TTL_S:
            return checked[1]
    try:
        response = httpx.get(f"{base}/models", timeout=3.0)
        names = {item.get("id") for item in response.json().get("data", [])} if response.is_success else set()
        ready = model in names or f"{model}:latest" in names
    except (httpx.HTTPError, ValueError):
        ready = False
    if not ready:
        log.warning("Modèle local « %s » indisponible sur %s : en cas de limite, ASARU attendra le fournisseur.",
                    model, base)
    with _LOCK:
        _READY[key] = (clock(), ready)
    return ready


def call(primary, fallback, ask_primary: Callable[[bool], R], ask_fallback: Callable[[], R]) -> R:
    """Run one call, Groq first then the local model.

    `primary` / `fallback` are the clients (`provider`, `model`, `settings`, `used`); `ask_primary(wait)` sends the
    call to the primary (`wait=False`: a 429 raises RateLimitedError at once); `ask_fallback()` sends it locally.
    """
    if fallback is None:
        return ask_primary(True)
    wait = paused_for(primary.provider, primary.model)
    if not wait:
        try:
            return ask_primary(False)
        except RateLimitedError as exc:
            wait = exc.retry_after_s
            pause(primary.provider, primary.model, wait)
            log.warning("%s demande d'attendre %.0f s : le modèle local %s prend le relais.",
                        primary.provider, wait, fallback.model)
    if local_ready(fallback.settings, fallback.provider, fallback.model):
        was_used = fallback.used  # a client marks itself used when called; only an answer counts
        try:
            result = ask_fallback()
            fallback.used = True
            return result
        except ProviderError as exc:
            fallback.used = was_used
            log.warning("Le modèle local %s n'a pas répondu (%s) : ASARU attend %s.",
                        fallback.model, exc, primary.provider)
    return ask_primary(True)
