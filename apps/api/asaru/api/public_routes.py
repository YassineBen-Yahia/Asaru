"""The only routes open without a session: system information, sign-up, sign-in and sign-out."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from asaru import __version__
from asaru.accounts.store import account_store
from asaru.api.account_routes import me_out
from asaru.api.deps import SESSION_COOKIE, SettingsDep
from asaru.api.models import BillingInfo, LoginIn, MeOut, ModuleInfo, RegisterIn, SystemInfo
from asaru.core.config import Settings
from asaru.core.pipeline import SELECTABLE, build_registry, resolve

router = APIRouter(prefix="/api")


@router.get("/system", response_model=SystemInfo)
def system_info(settings: SettingsDep) -> SystemInfo:
    registry = build_registry()
    modules = []
    for name in SELECTABLE:
        order, _ = resolve([name], registry)
        modules.append(ModuleInfo(id=name, requires=[m for m in order if m in SELECTABLE and m != name]))
    return SystemInfo(
        version=__version__,
        fake_mode=settings.fake_mode,
        cloud_allowed=settings.privacy.cloud_allowed,
        providers={
            "asr": settings.providers.asr,
            "llm": settings.providers.llm,
            "vision": settings.providers.vision,
        },
        modules=modules,
        billing=BillingInfo(
            commission=settings.billing.commission,
            commission_consentement=settings.billing.commission_consentement,
            prix_max_son=settings.billing.prix_max_son,
            devise=settings.billing.devise,
        ),
    )


def _cookie_options(settings: Settings) -> dict:
    return {"path": "/", "httponly": True, "samesite": "lax", "secure": settings.auth.cookie_secure}


def _open_session(response: Response, account_id: str, settings: Settings) -> None:
    days = settings.auth.session_jours
    token = account_store(settings).open_session(account_id, days)
    response.set_cookie(SESSION_COOKIE, token, max_age=days * 86400, **_cookie_options(settings))


@router.post("/auth/inscription", response_model=MeOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, response: Response, settings: SettingsDep) -> MeOut:
    """Creates the account (with the sign-up pack) and opens a session. Refusals answer 422 in French."""
    account = account_store(settings).register(body.email, body.password, body.pseudonyme, settings)
    _open_session(response, account.id, settings)
    return me_out(account, settings)


@router.post("/auth/connexion", response_model=MeOut)
def login(body: LoginIn, response: Response, settings: SettingsDep) -> MeOut:
    """One message for an unknown e-mail and a wrong password (401)."""
    account = account_store(settings).authenticate(body.email, body.password)
    _open_session(response, account.id, settings)
    return me_out(account, settings)


@router.post("/auth/deconnexion", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, settings: SettingsDep) -> None:
    """Closes the session server-side and clears the cookie; harmless without a session."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        account_store(settings).close_session(token)
    response.delete_cookie(SESSION_COOKIE, **_cookie_options(settings))
