"""Grounded AI ranking of library sounds for an editor-selected moment."""

from __future__ import annotations

from pydantic import BaseModel

from asaru.core.config import Settings
from asaru.core.llm import LLMClient, make_llm
from asaru.core.schemas import LibrarySound


class SoundSuggestion(BaseModel):
    sound_id: str
    raison: str  # une phrase : pourquoi ce son va avec ce moment


class SoundSuggestionsResult(BaseModel):
    suggestions: list[SoundSuggestion]


def suggest_sounds(settings: Settings, library: dict[str, LibrarySound], start: float, end: float,
                   dialogue: list[str], query: str = "", llm: LLMClient | None = None) -> list[SoundSuggestion]:
    """Sons de la bibliothèque qui conviennent au moment `start`–`end`, avec la raison de chacun.

    Appel prévu en réel : `ctx.llm` avec tous les sons publiés + le dialogue autour du moment, JSON validé par
    Pydantic (une raison par son), réponse en cache disque, comme les autres appels LLM.
    """
    if settings.fake_mode:
        from asaru.modules.fakes import fake_sound_suggestions

        return fake_sound_suggestions(query or " ".join(dialogue), library)
    payload = {"moment": {"start": start, "end": end}, "requete": query, "dialogue": dialogue,
               "sons": [{"id": sound.id, "titre": sound.titre, "tags": sound.tags,
                          "description": sound.description, "lieu": sound.lieu}
                         for sound in library.values()]}
    result = (llm or make_llm(settings)).complete_json(
        "sound_suggestions",
        "Classe les sons réels proposés pour ce moment. N'utilise que les IDs fournis; une phrase neutre par choix.",
        payload, SoundSuggestionsResult,
    )
    return [suggestion for suggestion in result.suggestions if suggestion.sound_id in library]
