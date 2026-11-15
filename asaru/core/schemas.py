"""Modèles de données partagés par le pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class PointType(str, Enum):
    son = "son"
    langue = "langue"
    sens = "sens"
    acces = "acces"


class Status(str, Enum):
    a_valider = "a_valider"
    approuve = "approuve"
    reecrit = "reecrit"
    rejete = "rejete"


ValidatorRole = Literal["realisatrice", "ingenieur_son", "sous_titreuse", "relecteur_sme"]

# Rôle de validation associé à chaque type de point.
DEFAULT_ROLE: dict[PointType, ValidatorRole] = {
    PointType.langue: "sous_titreuse",
    PointType.sens: "realisatrice",
    PointType.son: "ingenieur_son",
    PointType.acces: "relecteur_sme",
}


class Point(BaseModel):
    id: str  # "pp_001"
    project_id: str
    type: PointType
    start: float  # seconds
    end: float
    risk: str  # what would be lost, in French
    proposal: dict  # type-specific, see the *Proposal models below
    nature: Literal["ia", "humain"]
    validator_role: ValidatorRole
    status: Status = Status.a_valider
    linked_to: list[str] = []
    source_module: str


# Schémas utilisés pour valider les propositions stockées dans Point.proposal.


class LangueProposal(BaseModel):
    darija: str
    fr: str
    confidence: float


class SensProposal(BaseModel):
    glossary_id: str | None
    term: str
    note_short: str
    note_long: str
    in_glossary: bool


class SonCandidate(BaseModel):
    library_id: str
    score: float


class SonProposal(BaseModel):
    query: str
    candidates: list[SonCandidate]
    chosen: str | None
    gain_db: float


class AccesProposal(BaseModel):
    text_fr: str


PROPOSAL_MODELS: dict[PointType, type[BaseModel]] = {
    PointType.langue: LangueProposal,
    PointType.sens: SensProposal,
    PointType.son: SonProposal,
    PointType.acces: AccesProposal,
}


def validate_proposal(point_type: PointType, proposal: dict) -> dict:
    """Validate a proposal dict against its shape; extra keys are kept."""
    PROPOSAL_MODELS[point_type].model_validate(proposal)
    return proposal


# Projet et suivi d'exécution.


class ModuleAddition(BaseModel):
    module: str
    required_by: str


class Job(BaseModel):
    module: str
    status: Literal["en_attente", "en_cours", "termine", "echec"] = "en_attente"
    started_at: str | None = None
    finished_at: str | None = None
    duration_s: float | None = None  # measured, never estimated
    n_points: int = 0
    error: str | None = None


class Project(BaseModel):
    id: str
    created_at: str = Field(default_factory=utcnow)
    source_video: str
    duration_s: float | None = None
    modules_selected: list[str] = []
    modules_resolved: list[str] = []
    modules_added: list[ModuleAddition] = []
    jobs: list[Job] = []
    providers_used: list[dict] = []  # [{role, provider, model, cloud}]
    cloud_allowed: bool = True
    status: Literal["cree", "analyse", "valide", "exporte", "echec"] = "cree"
    export_duration_s: float | None = None


class Decision(BaseModel):
    point_id: str
    decision: Literal["approuve", "reecrit", "rejete"]
    role: ValidatorRole
    at: str = Field(default_factory=utcnow)
    mode: Literal["manuel", "approve_all"] = "manuel"


# Données de référence.


class LibrarySound(BaseModel):
    id: str
    fichier: str  # relative to data/library/sounds (or absolute)
    titre: str
    tags: list[str] = []
    lieu: str | None = None
    auteur: str | None = None
    licence: str | None = None
    # Cette valeur est réservée aux fixtures de test et ne peut pas désigner un enregistrement de la bibliothèque.
    nature: Literal["reel", "synthetique_test"] = "reel"
    voix_identifiables: bool | None = None
    sme_fr: str | None = None
    glossary_ref: str | None = None
    source_url: str | None = None


class GlossaryEntry(BaseModel):
    id: str
    formes: list[str]
    type: str
    note_courte: str
    note_longue: str
    valide_par: str | None = None
    statut: Literal["brouillon", "valide"] = "brouillon"
    source: str | None = None


# Artefacts intermédiaires.


class TranscriptSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str  # darija, Arabic script
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    low_confidence: bool = False


class SubtitleLine(BaseModel):
    index: int
    start: float
    end: float
    darija: str
    fr: str  # may contain one "\n" (max 2 lines)
    segment_id: int | None = None


class SoundEvent(BaseModel):
    start: float
    end: float
    label: str  # short French label
    query: str  # library search query
    present_in_audio: bool  # True: heard in the original soundtrack; False: missing
