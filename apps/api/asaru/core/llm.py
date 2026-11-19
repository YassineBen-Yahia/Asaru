"""LLM adapters (Groq, Ollama, fake). JSON output validated with Pydantic, one retry, disk cache."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from asaru.core.cache import DiskCache, hash_inputs
from asaru.core.config import Settings
from asaru.core.http import CloudNotAllowedError, ProviderError, request_with_retry

log = logging.getLogger("asaru.llm")
T = TypeVar("T", bound=BaseModel)

JSON_INSTRUCTION = (
    "\n\nRéponds UNIQUEMENT avec un objet JSON valide (aucun texte autour) conforme à ce "
    "schéma JSON :\n{schema}"
)


def _extract_json(raw: str) -> str:
    raw = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    if fenced:
        return fenced.group(1).strip()
    return raw


class LLMClient:
    provider = "base"
    cloud = False

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        self.settings = settings
        self.cache = cache or DiskCache(None)
        self.model = self._model_name()
        self.used = False
        self.n_calls = 0

    def _model_name(self) -> str:
        return self.settings.model_name(self.provider, "llm")

    def info(self) -> dict:
        return {"role": "llm", "provider": self.provider, "model": self.model, "cloud": self.cloud}

    def _chat(self, messages: list[dict], task: str) -> str:  # pragma: no cover - abstract
        raise NotImplementedError

    def complete_json(self, task: str, system: str, user: dict | str, schema: type[T]) -> T:
        """Ask for JSON matching `schema`. Retries once with the validation error on bad JSON."""
        self.used = True
        user_text = user if isinstance(user, str) else json.dumps(user, ensure_ascii=False)
        key = hash_inputs(self.provider, self.model, task, system, user_text)
        cached = self.cache.get(key, "llm")
        if cached is not None:
            return schema.model_validate(cached)

        schema_txt = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        messages = [
            {"role": "system", "content": system + JSON_INSTRUCTION.format(schema=schema_txt)},
            {"role": "user", "content": user_text},
        ]
        last_error = ""
        for attempt in range(2):
            raw = self._chat(messages, task)
            self.n_calls += 1
            try:
                obj = schema.model_validate(json.loads(_extract_json(raw)))
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = str(exc)[:800]
                log.warning("JSON invalide (tâche %s, essai %d) : %s", task, attempt + 1, last_error)
                messages += [
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": f"Ta réponse n'est pas un JSON valide pour le schéma : "
                        f"{last_error}\nRenvoie uniquement le JSON corrigé.",
                    },
                ]
                continue
            self.cache.set(key, "llm", obj.model_dump(mode="json"))
            return obj
        raise ProviderError(f"Réponse LLM invalide après 2 essais (tâche {task}) : {last_error}")


class OpenAICompatLLM(LLMClient):
    """Any OpenAI-compatible /chat/completions endpoint (Groq, Ollama /v1)."""

    def _headers(self) -> dict:
        return {}

    def _chat(self, messages: list[dict], task: str) -> str:
        url = self.settings.endpoints[self.provider].rstrip("/") + "/chat/completions"
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        http = self.settings.http
        with httpx.Client(timeout=http.timeout_s) as client:
            try:
                resp = request_with_retry(
                    lambda: client.post(url, json=body, headers=self._headers()),
                    max_retries=http.max_retries,
                    backoff_base_s=http.backoff_base_s,
                )
            except ProviderError as exc:
                # Some OpenAI-compatible models reject their own empty generation under
                # JSON enforcement. The prompt still requires JSON and complete_json
                # validates/retries it, so retry once without provider-side enforcement.
                if "json_validate_failed" not in str(exc):
                    raise
                body.pop("response_format")
                resp = request_with_retry(
                    lambda: client.post(url, json=body, headers=self._headers()),
                    max_retries=http.max_retries,
                    backoff_base_s=http.backoff_base_s,
                )
        return resp.json()["choices"][0]["message"]["content"]


def require_cloud(settings: Settings, provider: str) -> None:
    if not settings.privacy.cloud_allowed:
        raise CloudNotAllowedError(
            f"Mode cloud désactivé (privacy.cloud_allowed: false) : le fournisseur « {provider} » "
            f"refuse de s'exécuter. Choisissez un fournisseur local (ollama, faster_whisper) "
            f"dans config/settings.yaml ou autorisez explicitement le cloud."
        )


def groq_key() -> str:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise ProviderError("GROQ_API_KEY manquante : copiez .env.example en .env et ajoutez la clé.")
    return key


class GroqLLM(OpenAICompatLLM):
    provider = "groq"
    cloud = True

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        require_cloud(settings, self.provider)
        super().__init__(settings, cache)
        self._key = groq_key()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._key}"}


class OllamaLLM(OpenAICompatLLM):
    provider = "ollama"
    cloud = False


def make_llm(settings: Settings, cache: DiskCache | None = None) -> LLMClient:
    name = settings.providers.llm
    if name == "groq":
        return GroqLLM(settings, cache)
    if name == "ollama":
        return OllamaLLM(settings, cache)
    if name == "fake":
        from asaru.modules.fakes import FakeLLM

        return FakeLLM(settings, cache)
    raise ValueError(f"Fournisseur LLM inconnu : {name}")
