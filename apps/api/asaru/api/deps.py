"""FastAPI dependencies shared by every router: settings, repository, runner and the signed-in account."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from asaru.accounts.store import Account, account_store
from asaru.api.runner import AnalysisRunner
from asaru.core.config import Settings
from asaru.core.storage import ProjectRepository

SESSION_COOKIE = "asaru_session"


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_repo(request: Request) -> ProjectRepository:
    return request.app.state.repo


def get_runner(request: Request) -> AnalysisRunner:
    return request.app.state.runner


def current_account(request: Request) -> Account:
    """The account of the session cookie; 401 without a valid session (missing, unknown or expired)."""
    account = account_store(request.app.state.settings).account_for_token(request.cookies.get(SESSION_COOKIE))
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Connectez-vous pour continuer.")
    return account


SettingsDep = Annotated[Settings, Depends(get_settings)]
RepoDep = Annotated[ProjectRepository, Depends(get_repo)]
RunnerDep = Annotated[AnalysisRunner, Depends(get_runner)]
AccountDep = Annotated[Account, Depends(current_account)]
