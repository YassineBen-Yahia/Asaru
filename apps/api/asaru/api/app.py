"""FastAPI application factory."""

from __future__ import annotations

import logging
import math
import os
from concurrent.futures import Executor
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from asaru import __version__
from asaru.accounts.store import AccountError, AuthError
from asaru.accounts.throttle import Throttle, TooManyAttempts
from asaru.api import (
    account_routes,
    admin_routes,
    export_routes,
    library_routes,
    point_routes,
    project_routes,
    public_routes,
    registre_compte_routes,
    registre_routes,
    subtitle_routes,
)
from asaru.api.runner import AnalysisRunner, refund_failed_analysis
from asaru.billing.errors import BillingConflict, BillingError, InsufficientCredits, PaidSoundLocked, QuoteChanged
from asaru.core.config import Settings, load_settings
from asaru.core.http import CloudNotAllowedError, ProviderError
from asaru.core.media import MediaError
from asaru.core.pipeline import DependencyError, recover_interrupted
from asaru.core.storage import open_repository
from asaru.library.publish import LibraryConflict, NotOwner, PublishError
from asaru.registry.store import RegistryError

log = logging.getLogger("asaru.api")

DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"


def _error(code: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    # Same shape as FastAPI's HTTPException body, so the UI reads `detail` everywhere.
    return JSONResponse(status_code=code, content={"detail": message}, headers=headers)


def create_app(settings: Settings | None = None, executor: Executor | None = None) -> FastAPI:
    settings = settings or load_settings()
    repo = open_repository(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        for pid in recover_interrupted(repo):
            log.warning("Analyse interrompue marquée en échec : %s", pid)
        # Every failed project, not only the ones just recovered: a refund that failed earlier (database locked,
        # process stopped after the pipeline saved `echec`) is retried here. A project in `echec` only holds
        # debits of failed runs, and a debit is never refunded twice.
        for pid in repo.list_ids():
            project = repo.load_project(pid)
            # An analysis added to a project that held work leaves it editable: its debit is marked on the project.
            if project.status == "echec" or project.debit_analyse is not None:
                refund_failed_analysis(settings, repo, pid)
        yield
        app.state.runner.shutdown()

    app = FastAPI(title="Asaru API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.repo = repo
    app.state.runner = AnalysisRunner(settings, repo, executor)
    app.state.throttle = Throttle()

    origins = [o.strip() for o in os.environ.get("ASARU_CORS_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
    if "*" in origins:
        # With credentials, Starlette would echo any Origin: every site could read a signed-in user's data.
        raise ValueError("ASARU_CORS_ORIGINS ne peut pas contenir « * » : listez les origines.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,  # the session cookie; origins are listed, never "*"
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "Content-Range", "Accept-Ranges"],
    )

    @app.exception_handler(DependencyError)
    async def _dependency(_: Request, exc: DependencyError) -> JSONResponse:
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    @app.exception_handler(ValidationError)
    async def _validation(_: Request, exc: ValidationError) -> JSONResponse:
        first: dict[str, Any] = dict(exc.errors()[0]) if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()))
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                      f"Proposition invalide{f' ({where})' if where else ''} : {first.get('msg', exc)}")

    @app.exception_handler(PublishError)
    async def _publish(_: Request, exc: PublishError) -> JSONResponse:
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    @app.exception_handler(RegistryError)
    async def _registry(_: Request, exc: RegistryError) -> JSONResponse:
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    @app.exception_handler(LibraryConflict)
    async def _library_conflict(_: Request, exc: LibraryConflict) -> JSONResponse:
        return _error(status.HTTP_409_CONFLICT, str(exc))

    @app.exception_handler(NotOwner)
    async def _not_owner(_: Request, exc: NotOwner) -> JSONResponse:
        return _error(status.HTTP_403_FORBIDDEN, str(exc))

    # Handlers are picked by the exception's MRO: AccountError, BillingError and PublishError all subclass
    # ValueError, and each has its own handler (none is registered for ValueError itself).
    @app.exception_handler(AccountError)
    async def _account(_: Request, exc: AccountError) -> JSONResponse:
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    @app.exception_handler(TooManyAttempts)
    async def _too_many(_: Request, exc: TooManyAttempts) -> JSONResponse:
        return _error(status.HTTP_429_TOO_MANY_REQUESTS, str(exc), {"Retry-After": str(math.ceil(exc.retry_after_s))})

    @app.exception_handler(AuthError)
    async def _auth(_: Request, exc: AuthError) -> JSONResponse:
        return _error(status.HTTP_401_UNAUTHORIZED, str(exc))

    @app.exception_handler(InsufficientCredits)
    async def _insufficient(_: Request, exc: InsufficientCredits) -> JSONResponse:
        return _error(status.HTTP_402_PAYMENT_REQUIRED, str(exc))

    @app.exception_handler(PaidSoundLocked)
    async def _paid_sound_locked(_: Request, exc: PaidSoundLocked) -> JSONResponse:
        return _error(status.HTTP_402_PAYMENT_REQUIRED, str(exc))

    @app.exception_handler(BillingError)
    async def _billing(_: Request, exc: BillingError) -> JSONResponse:
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))

    @app.exception_handler(BillingConflict)
    async def _billing_conflict(_: Request, exc: BillingConflict) -> JSONResponse:
        return _error(status.HTTP_409_CONFLICT, str(exc))

    @app.exception_handler(QuoteChanged)
    async def _quote_changed(_: Request, exc: QuoteChanged) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc), "devis": exc.quote})

    @app.exception_handler(MediaError)
    async def _media(_: Request, exc: MediaError) -> JSONResponse:
        log.error("Erreur ffmpeg : %s", exc)
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le traitement vidéo (ffmpeg) a échoué.")

    @app.exception_handler(CloudNotAllowedError)
    async def _cloud(_: Request, exc: CloudNotAllowedError) -> JSONResponse:
        return _error(status.HTTP_409_CONFLICT, str(exc))

    @app.exception_handler(ProviderError)
    async def _provider(_: Request, exc: ProviderError) -> JSONResponse:
        return _error(status.HTTP_502_BAD_GATEWAY, str(exc))

    app.include_router(public_routes.router)
    app.include_router(registre_routes.router)  # open without a session, like public_routes
    app.include_router(account_routes.router)
    app.include_router(registre_compte_routes.router)
    app.include_router(admin_routes.router)
    for domain in (library_routes, project_routes, subtitle_routes, point_routes, export_routes):
        app.include_router(domain.router)
    return app
