"""Run independent model calls at the same time, results in the input order.

With `max_workers <= 1` (a single machine, the default) the calls run one after the other in the caller's
thread, exactly as before. The real limit is the machines' slots (`core/workers.py`): this only lets the
calls queue there together instead of waiting for each other here."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


def run_parallel(fn: Callable[[T], R], items: Iterable[T], max_workers: int) -> list[R]:
    items = list(items)
    if max_workers <= 1 or len(items) <= 1:
        return [fn(item) for item in items]
    with ThreadPoolExecutor(max_workers=min(max_workers, len(items)), thread_name_prefix="asaru-appel") as pool:
        futures = [pool.submit(fn, item) for item in items]
        try:
            return [future.result() for future in futures]
        except BaseException:
            for future in futures:  # one call failed: the module fails, the calls not started are dropped
                future.cancel()
            raise
