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
    # SME réécrit par l'utilisateur pour ce projet seulement (le texte du créateur reste celui de la bibliothèque).
    sme_texte: str | None = None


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


# `importe` : clip importé sans aucune analyse (rien n'a tourné, rien n'a été débité), modifiable à la main.
ProjectStatus = Literal["cree", "importe", "en_analyse", "analyse", "valide", "exporte", "echec"]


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
    # Analyse lancée sur un projet qui avait déjà du travail (import sans analyse, ou autre analyse) : le statut
    # d'avant, retrouvé à la fin (échec compris : un échec ne doit jamais verrouiller ce qui a été fait à la main).
    statut_avant_analyse: ProjectStatus | None = None
    # Débit (écriture du registre) de cette analyse tardive : lui seul est remboursé si elle échoue.
    debit_analyse: int | None = None
    export_duration_s: float | None = None
    # Per-module local energy measurements or explicit non-measurement states.
    energy: dict = Field(default_factory=lambda: {"version_methode": "1.0", "modules": []})
    owner_id: str | None = None  # compte propriétaire (nul : données d'avant les comptes)


class Decision(BaseModel):
    point_id: str
    decision: Literal["approuve", "reecrit", "rejete"]
    at: str = Field(default_factory=utcnow)
    mode: Literal["manuel", "approve_all"] = "manuel"


# Données de référence.


class SoundNote(BaseModel):
    """Note culturelle fournie avec un son, telle que son créateur l'a décidée à la publication."""

    term: str = Field(min_length=1)
    note_short: str = Field(min_length=1)
    note_long: str = ""
    # glossaire : reprise telle quelle d'une entrée du glossaire ; ia : proposition de l'IA approuvée ;
    # ia_reecrite : proposition de l'IA réécrite par le créateur ; createur : écrite par le créateur.
    redigee_par: Literal["glossaire", "ia", "ia_reecrite", "createur"]
    glossary_id: str | None = None
    in_glossary: bool = False
    modele: str | None = None  # "fournisseur/modèle" quand l'IA a proposé la note


class LibrarySound(BaseModel):
    id: str
    # equipe : relatif à data/library/sounds ; createur : relatif à storage/library (ou absolu)
    fichier: str
    titre: str
    tags: list[str] = []
    lieu: str | None = None
    auteur: str | None = None  # pseudonyme public du créateur
    licence: str | None = None
    # Cette valeur est réservée aux fixtures de test et ne peut pas désigner un enregistrement de la bibliothèque.
    nature: Literal["reel", "synthetique_test"] = "reel"
    voix_identifiables: bool | None = None
    # Obligatoire : un son ne peut pas entrer dans la bibliothèque sans son sous-titre SME.
    sme_fr: str = Field(min_length=1)
    glossary_ref: str | None = None
    source_url: str | None = None
    # equipe : importé de data/library/records.yaml ; createur : publié dans l'application.
    origine: Literal["equipe", "createur"] = "equipe"
    description: str | None = None
    contexte: str | None = None  # moment, circonstance (ex. : matinée, jour de marché)
    note: SoundNote | None = None
    consentement_entrainement: bool | None = None  # None : non renseigné (sons de l'équipe)
    consentement_retire_le: str | None = None
    garanties: list[str] = []  # clés de asaru.library.publish.GARANTIES
    garanties_le: str | None = None
    # Pas de modération : un son est publié dès qu'il est envoyé (document de référence v1.2).
    statut: Literal["publie", "retire"] = "publie"
    publie_le: str | None = None
    retire_le: str | None = None
    owner_id: str | None = None  # compte du créateur ; nul pour un son de l'équipe
    prix: int = Field(0, ge=0)  # prix fixé par le créateur, en crédits (0 : gratuit)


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
    # "medium" is retained for a human check; low-confidence segments are omitted altogether.
    confidence: Literal["high", "medium"] = "high"
    low_confidence: bool = False


class SubtitleLine(BaseModel):
    index: int
    start: float
    end: float
    darija: str
    fr: str  # may contain one "\n" (max 2 lines)
    segment_id: int | None = None
    # A retained ASR segment was uncertain enough that the creator should listen and verify it.
    verification_required: bool = False
    # "humain" once the user rewrote or added the line; the passport counts them.
    nature: Literal["ia", "humain"] = "ia"
    # The times the generator gave, kept the first time the user moves or trims the line (None = never retimed).
    start_ia: float | None = None
    end_ia: float | None = None


class SoundEvent(BaseModel):
    start: float
    end: float
    label: str  # short French label
    query: str  # library search query
    present_in_audio: bool  # True: heard in the original soundtrack; False: missing
    scene_description: str = ""  # factual visual/audio context, shown to the editor
    sme_draft: str | None = None  # bracketed draft, editable before export
