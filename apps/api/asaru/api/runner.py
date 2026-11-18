"""Background analysis jobs and per-project locks.

Analyses run in a small thread pool so the HTTP request returns at once; progress is
persisted to the database after every module and streamed to the UI over SSE.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from concurrent.futures import Executor, Future, ThreadPoolExecutor

from asaru.billing.ledger import refund_analysis
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.pipeline import analyse_project
from asaru.core.storage import ProjectRepository

log = logging.getLogger("asaru.api.runner")


def refund_failed_analysis(settings: Settings, repo: ProjectRepository, project_id: str) -> None:
    """Refunds the debit of a failed analysis (never twice: see `refund_analysis`). A refund that fails is
    logged, not raised: the analysis has failed anyway, and a later call can still refund it.

    An analysis added to a project that already held work (`debit_analyse` set, 0 when it cost nothing) refunds
    only its own debit: the earlier analyses succeeded and stay paid."""
    try:
        project = repo.load_project(project_id)
        late = project.debit_analyse is not None
        amount = refund_analysis(database_for(settings), project_id, entry_id=project.debit_analyse if late else None)
        if late:
            project.debit_analyse = None
            repo.save_project(project)
    except Exception:
        log.exception("Remboursement de l'analyse du projet %s impossible", project_id)
        return
    if amount:
        log.info("Analyse du projet %s remboursée : %s crédits", project_id, amount)


class AnalysisRunner:
    def __init__(self, settings: Settings, repo: ProjectRepository, executor: Executor | None = None):
        self.settings = settings
        self.repo = repo
        # Two analyses at once: ffmpeg and model calls are heavy, more would only queue at the providers.
        self.executor = executor or ThreadPoolExecutor(max_workers=2, thread_name_prefix="asaru-analyse")
        self._locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._locks_guard = threading.Lock()
        self._running: set[str] = set()

    def lock(self, project_id: str) -> threading.Lock:
        """Serialises every write to one project (decisions, export, deletion)."""
        with self._locks_guard:
            return self._locks[project_id]

    def is_running(self, project_id: str) -> bool:
        return project_id in self._running

    def start(self, project_id: str) -> Future:
        self._running.add(project_id)
        return self.executor.submit(self._run, project_id)

    def _run(self, project_id: str) -> None:
        try:
            analyse_project(project_id, self.settings, self.repo,
                            echo=lambda msg: log.info("[%s] %s", project_id, msg))
        except Exception:
            # The failure (module, error) is already recorded in the project by the pipeline.
            log.exception("Analyse du projet %s en échec", project_id)
            refund_failed_analysis(self.settings, self.repo, project_id)
        finally:
            self._running.discard(project_id)

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
