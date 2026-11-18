"""Suggestions de sons par l'IA pour un moment du film : SQUELETTE, rien de réel pour l'instant.

Idée visée : l'IA classe la bibliothèque contre la scène et dit pourquoi, pour chaque son. En mode simulé
(`ASARU_FAKE`) la réponse est un recoupement de mots-clés avec une raison d'exemple ; en mode réel la fonction
lève `NotImplementedError`, comme `FasterWhisperASR`. Aucune interface ne l'appelle encore.
"""

from __future__ import annotations

from pydantic import BaseModel

from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound


class SoundSuggestion(BaseModel):
    sound_id: str
    raison: str  # une phrase : pourquoi ce son va avec ce moment


def suggest_sounds(settings: Settings, library: dict[str, LibrarySound], start: float, end: float,
                   dialogue: list[str], query: str = "") -> list[SoundSuggestion]:
    """Sons de la bibliothèque qui conviennent au moment `start`–`end`, avec la raison de chacun.

    Appel prévu en réel : `ctx.llm` avec tous les sons publiés + le dialogue autour du moment, JSON validé par
    Pydantic (une raison par son), réponse en cache disque, comme les autres appels LLM.
    """
    if settings.fake_mode:
        from asaru.modules.fakes import fake_sound_suggestions

        return fake_sound_suggestions(query or " ".join(dialogue), library)
    raise NotImplementedError("suggest_sounds : le classement par l'IA n'est pas encore construit")
