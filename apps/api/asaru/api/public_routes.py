"""The only routes open without a session: system information, sign-up, sign-in and sign-out."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from asaru import __version__
from asaru.accounts.store import AuthError, account_store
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


def client_ip(request: Request) -> str:
    """The direct peer's address. Behind a reverse proxy every client would share the proxy's address:
    the proxy must then pass the real one (uvicorn --proxy-headers --forwarded-allow-ips)."""
    return request.client.host if request.client else "inconnue"


@router.post("/auth/inscription", response_model=MeOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, response: Response, settings: SettingsDep) -> MeOut:
    """Creates the account (with the sign-up pack) and opens a session. Refusals answer 422 in French.

    Each account gets free credits: sign-ups per IP address are limited (429)."""
    cfg, throttle = settings.auth, request.app.state.throttle
    key, window = ("inscription-ip", client_ip(request)), cfg.inscriptions_fenetre_min * 60
    throttle.check(key, cfg.inscriptions_ip_max, window, "Trop de comptes créés depuis cette adresse.")
    account = account_store(settings).register(body.email, body.password, body.pseudonyme, settings)
    throttle.hit(key, window)
    _open_session(response, account.id, settings)
    return me_out(account, settings)


@router.post("/auth/connexion", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, settings: SettingsDep) -> MeOut:
    """One message for an unknown e-mail and a wrong password (401).

    Failures are counted per e-mail address and per IP address: past the limit, 429 for the rest of the window,
    even with the right password. A successful sign-in clears the e-mail's counter."""
    cfg, throttle = settings.auth, request.app.state.throttle
    window = cfg.tentatives_fenetre_min * 60
    by_email = ("connexion", body.email.strip().lower())
    by_ip = ("connexion-ip", client_ip(request))
    message = "Trop de tentatives de connexion."
    throttle.check(by_email, cfg.tentatives_max, window, message)
    throttle.check(by_ip, cfg.tentatives_ip_max, window, message)
    try:
        account = account_store(settings).authenticate(body.email, body.password)
    except AuthError:
        throttle.hit(by_email, window)
        throttle.hit(by_ip, window)
        raise
    throttle.clear(by_email)
    _open_session(response, account.id, settings)
    return me_out(account, settings)


@router.post("/auth/deconnexion", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, settings: SettingsDep) -> None:
    """Closes the session server-side and clears the cookie; harmless without a session."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        account_store(settings).close_session(token)
    response.delete_cookie(SESSION_COOKIE, **_cookie_options(settings))
