"""Cultural note proposed for a sound before it is published. Nothing is saved here: the creator
approves, rewrites or discards the proposal on the form, and only the note they decided on is sent.

The glossary comes first (no model call); otherwise the configured LLM says whether the sound
carries a reference that a foreign audience would miss.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from asaru.core.cache import DiskCache
from asaru.core.config import Settings
from asaru.core.llm import make_llm
from asaru.core.schemas import SoundNote
from asaru.modules.culture.glossary import find_in_text, load_glossary
from asaru.modules.culture.module import shorten

SOUND_NOTE_SYSTEM = """Tu aides une personne qui publie un enregistrement sonore tunisien dans une bibliothèque de sons
destinée à des films présentés à un public francophone étranger.
On te donne la fiche du son (titre, description, mots-clés, lieu, contexte).
Dis si ce son porte une référence culturelle tunisienne qu'un spectateur étranger risque de ne pas comprendre
(rite, fête, métier, lieu, objet, coutume). Si oui, donne le terme, une note courte en français
({max_short} caractères MAXIMUM) et une note longue (2 à 3 phrases). Si non, « reference » vaut false.
N'invente pas de faits ; ton neutre, sans exotisme ni jugement. La note sera relue par un humain."""


class SoundNoteLLM(BaseModel):
    reference: bool
    term: str = ""
    note_short: str = ""
    note_long: str = ""


class NoteRequest(BaseModel):
    titre: str
    description: str = ""
    tags: list[str] = []
    lieu: str = ""
    contexte: str = ""


class NoteSuggestion(BaseModel):
    note: SoundNote | None
    source: Literal["glossaire", "llm", "aucune"]
    glossary_statut: str | None = None
    avertissement: str | None = None


def suggest_note(req: NoteRequest, settings: Settings) -> NoteSuggestion:
    text = " ".join([req.titre, req.description, *req.tags, req.lieu, req.contexte])
    glossary = load_glossary(settings.resolve(settings.paths.glossary))
    matches = find_in_text(text, glossary, settings.culture.fuzzy_threshold)
    if matches:
        entry = matches[0].entry
        return NoteSuggestion(
            note=SoundNote(term=entry.formes[0], note_short=entry.note_courte, note_long=entry.note_longue,
                           redigee_par="glossaire", glossary_id=entry.id, in_glossary=True),
            source="glossaire", glossary_statut=entry.statut,
            avertissement=None if entry.statut == "valide"
            else "Entrée du glossaire en brouillon : elle n'est pas encore validée par un relecteur tunisien.",
        )

    max_short = settings.culture.note_short_max
    llm = make_llm(settings, DiskCache(settings.resolve(settings.paths.library_uploads) / ".cache"))
    out = llm.complete_json("sound_note", SOUND_NOTE_SYSTEM.format(max_short=max_short),
                            req.model_dump(), SoundNoteLLM)
    if not out.reference or not out.term.strip() or not out.note_short.strip():
        return NoteSuggestion(note=None, source="aucune")
    return NoteSuggestion(
        note=SoundNote(term=out.term.strip(), note_short=shorten(out.note_short, max_short),
                       note_long=out.note_long.strip(), redigee_par="ia", in_glossary=False,
                       modele=f"{llm.provider}/{llm.model}"),
        source="llm",
        avertissement="Hors glossaire, à vérifier : cette note ne s'appuie sur aucune entrée du glossaire.",
    )
