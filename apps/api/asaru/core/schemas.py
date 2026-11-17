"""Modèles de données partagés par le pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class PointType(str, Enum):
    # Deux types seulement. La langue (sous-titres de tout le clip) et l'accès (SME porté par
    # chaque son de la bibliothèque) sont traités autrement, jamais sous forme de points.
    son = "son"
    sens = "sens"


class Status(str, Enum):
    a_valider = "a_valider"
    approuve = "approuve"
    reecrit = "reecrit"
    rejete = "rejete"


class Point(BaseModel):
    id: str  # "pp_001"
    project_id: str
    type: PointType
    start: float  # seconds
    end: float
    risk: str  # what would be lost, in French
    proposal: dict  # type-specific, see the *Proposal models below
    nature: Literal["ia", "humain"]
    status: Status = Status.a_valider
    linked_to: list[str] = []
    source_module: str


# Schémas utilisés pour valider les propositions stockées dans Point.proposal.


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
    # Le SME du son choisi est ajouté à la couche accessibilité ; l'utilisateur peut le décocher.
    sme_actif: bool = True


PROPOSAL_MODELS: dict[PointType, type[BaseModel]] = {
    PointType.sens: SensProposal,
    PointType.son: SonProposal,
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


ProjectStatus = Literal["cree", "en_analyse", "analyse", "valide", "exporte", "echec"]


class Project(BaseModel):
    id: str
    title: str = ""  # titre de travail, affiché dans l'interface
    created_at: str = Field(default_factory=utcnow)
    source_video: str  # nom du fichier importé
    rights_declared_at: str | None = None  # déclaration de droits faite à l'import
    duration_s: float | None = None
    modules_selected: list[str] = []
    modules_resolved: list[str] = []
    modules_added: list[ModuleAddition] = []
    jobs: list[Job] = []
    providers_used: list[dict] = []  # [{role, provider, model, cloud}]
    cloud_allowed: bool = True
    status: ProjectStatus = "cree"
    export_duration_s: float | None = None


class Decision(BaseModel):
    point_id: str
    decision: Literal["approuve", "reecrit", "rejete"]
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
    # Obligatoire : un son ne peut pas entrer dans la bibliothèque sans son sous-titre SME.
    sme_fr: str = Field(min_length=1)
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
