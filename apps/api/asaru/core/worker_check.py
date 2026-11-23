"""Is each machine of the distributed computing ready? (scripts/check_workers.py, scripts/bench_distributed.py)

For an Ollama machine: reachable, its version, the models it holds, a timed test answer, and how much of the
loaded model sits on the graphics card (`/api/ps`: what is not in VRAM runs on the processor, much slower)."""

from __future__ import annotations

import time

import httpx

from asaru.core.config import Settings, WorkerCfg

ROLES = ("llm", "vision")
TEST_PROMPT = "Réponds seulement : OK"


def use_ollama(settings: Settings, model: str | None = None) -> None:
    """The scripts' `--ollama [model]`: llm and vision go through Ollama for this run, settings.yaml untouched."""
    settings.providers.llm = settings.providers.vision = "ollama"
    if model:
        settings.models.setdefault("ollama", {}).update(llm=model, vision=model)


def machines_in_use(settings: Settings) -> list[dict]:
    """The machines the current providers would call, merged by address: [{url, label, provider, roles}]."""
    found: dict[str, dict] = {}
    for role in ROLES:
        provider = getattr(settings.providers, role)
        if provider == "fake" or (role == "vision" and settings.fake_mode):
            continue
        machines = settings.workers(provider, role)
        if not machines and provider in settings.endpoints:
            machines = [WorkerCfg(url=settings.endpoints[provider], name="adresse unique")]
        model = settings.models.get(provider, {}).get(role, "")
        for machine in machines:
            entry = found.setdefault(machine.url, {"url": machine.url, "label": machine.label,
                                                   "provider": provider, "roles": {}})
            entry["roles"][role] = model
    return list(found.values())


def has_model(names: list[str], model: str) -> bool:
    return model in names or (":" not in model and f"{model}:latest" in names)


def chat_once(url: str, model: str, timeout: httpx.Timeout) -> float:
    """One tiny answer from `model`; returns its time in seconds (the first one includes loading the model)."""
    body = {"model": model, "messages": [{"role": "user", "content": TEST_PROMPT}], "max_tokens": 5,
            "temperature": 0}
    t0 = time.perf_counter()
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url.rstrip("/") + "/chat/completions", json=body)
        resp.raise_for_status()
    return round(time.perf_counter() - t0, 2)


def probe_ollama(url: str, models: list[str], settings: Settings, generate: bool = True) -> dict:
    """What one Ollama machine can do now. Never raises: blocking problems in `problemes`, the rest (a model
    partly on the processor) in `avertissements`."""
    base = url.rstrip("/").removesuffix("/v1")
    timeout = httpx.Timeout(settings.http.timeout_s, connect=settings.http.connect_timeout_s)
    out: dict = {"joignable": False, "version": "", "modeles": {}, "problemes": [], "avertissements": []}
    try:
        with httpx.Client(timeout=timeout) as client:
            out["version"] = client.get(base + "/api/version").json().get("version", "")
            names = [m.get("name", "") for m in client.get(base + "/api/tags").json().get("models", [])]
    except (httpx.HTTPError, ValueError) as exc:
        out["problemes"].append(f"injoignable ({type(exc).__name__} : {exc})")
        return out
    out["joignable"] = True
    for model in dict.fromkeys(m for m in models if m):
        info: dict = {"present": has_model(names, model)}
        out["modeles"][model] = info
        if not info["present"]:
            out["problemes"].append(f"modèle « {model} » absent (ollama pull {model})")
            continue
        if generate:
            try:
                info["premier_appel_s"] = chat_once(url, model, timeout)  # loads it if needed
                info["appel_chaud_s"] = chat_once(url, model, timeout)
            except httpx.HTTPError as exc:
                out["problemes"].append(f"« {model} » ne répond pas ({type(exc).__name__} : {exc})")
    try:
        with httpx.Client(timeout=timeout) as client:
            loaded = client.get(base + "/api/ps").json().get("models", [])
    except (httpx.HTTPError, ValueError):
        loaded = []
    for entry in loaded:
        name = str(entry.get("name") or entry.get("model") or "")
        found = next((m for m in out["modeles"] if name == m or name == f"{m}:latest"), None)
        if found and entry.get("size"):
            share = round(100 * entry.get("size_vram", 0) / entry["size"])
            out["modeles"][found]["sur_la_carte_pct"] = share
            if share < 100:
                out["avertissements"].append(
                    f"« {found} » n'est qu'à {share} % sur la carte graphique : le reste tourne sur le processeur "
                    "(lent). Un modèle plus petit, ou plus quantifié, tiendrait entièrement.")
    return out
