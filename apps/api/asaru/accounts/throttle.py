"""Limits on repeated attempts (sign-in, sign-up, password change): a guessed password costs time.

In memory, one `Throttle` per API instance (`app.state.throttle`): a restart forgets the counters, and several API
processes would each count on their own (one process today). Limits live in `settings.yaml` → `auth`.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class TooManyAttempts(Exception):
    """Answered 429 with Retry-After: `retry_after_s` is when the oldest counted attempt leaves the window."""

    def __init__(self, message: str, retry_after_s: float):
        super().__init__(message)
        self.retry_after_s = retry_after_s


def wait_text(seconds: float) -> str:
    minutes = max(1, math.ceil(seconds / 60))
    return f"{minutes} minute" + ("s" if minutes > 1 else "")


class Throttle:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = {}

    def _recent(self, key: tuple[str, str], window_s: float) -> deque[float]:
        hits = self._hits.setdefault(key, deque())
        now = self._clock()
        while hits and now - hits[0] >= window_s:
            hits.popleft()
        return hits

    def check(self, key: tuple[str, str], limit: int, window_s: float, message: str) -> None:
        """Raise TooManyAttempts when `key` already reached `limit` attempts in the last `window_s` seconds."""
        with self._lock:
            hits = self._recent(key, window_s)
            if len(hits) >= limit:
                retry = window_s - (self._clock() - hits[0])
                raise TooManyAttempts(f"{message} Réessayez dans {wait_text(retry)}.", retry)

    def hit(self, key: tuple[str, str], window_s: float) -> None:
        """Count one attempt for `key`."""
        with self._lock:
            self._recent(key, window_s).append(self._clock())

    def clear(self, key: tuple[str, str]) -> None:
        with self._lock:
            self._hits.pop(key, None)
