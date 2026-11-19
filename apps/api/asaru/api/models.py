"""Request and response models of the HTTP API (the pipeline contract lives in core/schemas.py)."""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from asaru.accounts.store import Account
from asaru.billing.export import ExportQuote
from asaru.billing.pricing import AnalysisQuote, SoundPrice
from asaru.core.schemas import LibrarySound, Point, Project, Status, SubtitleLine
from asaru.export.passport import processing_mode
from asaru.library.suggest import SoundSuggestion

TERMINAL_STATUSES = {"importe", "analyse", "valide", "exporte", "echec"}


# Passwords are bounded so an unauthenticated request cannot make scrypt hash an arbitrarily long input.
# Other rules (e-mail format, lengths) are checked by AccountStore, with French messages.
class RegisterIn(BaseModel):
    email: str
    password: str = Field(max_length=256)
    pseudonyme: str


class LoginIn(BaseModel):
    email: str
    password: str = Field(max_length=256)


class ProfileIn(BaseModel):
    pseudonyme: str = Field(max_length=200)  # the length rule (2 to 40) is checked by AccountStore, in French


class PasswordIn(BaseModel):
    mot_de_passe_actuel: str = Field(max_length=256)
    nouveau_mot_de_passe: str = Field(max_length=256)


class MeOut(BaseModel):
    account: Account
    credits: int
    credits_sons: int  # the part of `credits` that can pay paying sounds (not the free sign-up credits)
    gains_disponibles: int
    gains_en_attente: int
    est_admin: bool = False  # may confirm registry reports (the admin page is shown only to these accounts)


class AnalysisQuoteOut(BaseModel):
    quote: AnalysisQuote
    solde: int
    suffisant: bool
    solde_apres: int
    part_du_solde_pct: float | None


class PackOut(BaseModel):
    id: str
    nom: str
    prix: float  # provisoire, dans `devise`
    devise: str
    credits: int
    offert_a_l_inscription: bool
    prix_par_credit: float  # 0 pour le pack offert


class SaleOut(BaseModel):
    """Une vente de son. Le projet de l'acheteur n'y figure jamais."""

    sound_id: str
    titre: str
    credits: int
    le: str
    disponible_le: str | None


class WithdrawalOut(BaseModel):
    credits: int
    montant: str  # décimal en texte, provisoire
    devise: str
    le: str
    statut: str  # "simule" : aucun virement n'est effectué


class GainsOut(BaseModel):
    disponibles: int
    en_attente: int
    prochaine_disponibilite: str | None
    seuil_retrait: int
    taux_conversion: float
    devise: str
    ventes: list[SaleOut]
    retraits: list[WithdrawalOut]


class WithdrawIn(BaseModel):
    credits: int


class RelaunchIn(BaseModel):
    cout_accepte: int  # the cost shown to the user; 409 with the new quote if it changed
    # Analyses to add to a project that is not in failure (subtitles, culture, foley); ignored when relaunching a
    # failed one, which runs again the modules it had.
    modules: list[str] = []


class ModuleInfo(BaseModel):
    id: str
    requires: list[str]  # other selectable modules that get enabled with this one


class BillingInfo(BaseModel):
    """What the publish form needs to preview a sound's price (provisional values, config/settings.yaml)."""

    commission: float
    commission_consentement: float  # reduced rate while the creator consents to training
    prix_max_son: int
    devise: str


class SystemInfo(BaseModel):
    version: str
    fake_mode: bool
    cloud_allowed: bool
    providers: dict[str, str]
    modules: list[ModuleInfo]
    billing: BillingInfo


class ProjectStats(BaseModel):
    jobs_total: int
    jobs_done: int
    current_job: str | None
    points_total: int
    by_type: dict[str, int]
    by_status: dict[str, int]
    processing_mode: str | None  # "cloud" / "local" / "simulé …" once a model was called
    exported: bool


class ProjectOut(BaseModel):
    project: Project
    stats: ProjectStats


class DecisionIn(BaseModel):
    decision: Literal["approuve", "reecrit", "rejete"]
    proposal: dict | None = None  # required when decision == "reecrit"


class ManualNoteIn(BaseModel):
    """A cultural note the user writes by hand, with no AI point: when it shows, what it explains, the note."""

    start: float
    end: float
    term: str = Field(max_length=80)
    note_short: str = Field(max_length=80)  # what the viewer reads (the editor's NOTE_SHORT_MAX)
    note_long: str = Field("", max_length=1000)  # optional detail; the short note stands in when empty


class ManualSoundIn(BaseModel):
    """A sound the user adds by hand, with no AI point: when it plays and which library sound."""

    type: Literal["son"] = "son"
    # NaN and Infinity parse as floats: manual.py refuses them (a Pydantic refusal would crash its own 422 body).
    start: float
    end: float
    chosen: str
    gain_db: float | None = None  # None: the default foley gain


class IntervalIn(BaseModel):
    start: float
    end: float


class SoundSuggestionsIn(BaseModel):
    start: float
    end: float
    query: str = ""


class SoundSuggestionsOut(BaseModel):
    suggestions: list[SoundSuggestion]


class SmeIn(BaseModel):
    active: bool | None = None  # on or off
    texte: str | None = None  # the SME rewritten for this project; "" goes back to the creator's text


class LicencesOut(BaseModel):
    """The sounds whose licence the project holds: they play without the tag in the editor."""

    sons: list[str]


class LicenceOut(BaseModel):
    sound_id: str
    licence_id: str
    gratuite: bool
    deja_licencie: bool  # the project already held it: nothing was charged
    total: int  # what this purchase cost (0 if free or already held)


class DecisionOut(BaseModel):
    point: Point
    created: list[Point]  # cultural notes that came with a sound just placed
    removed: list[str]  # IDs of notes withdrawn because their sound was rejected or replaced
    project: ProjectOut


class PointsChangeOut(BaseModel):
    """What a move or a deletion of a manual sound changed: the points to replace and the ids to drop."""

    points: list[Point]
    removed: list[str]
    project: ProjectOut


class ApproveAllOut(BaseModel):
    decisions: int
    project: ProjectOut


class SubtitlesOut(BaseModel):
    lines: list[SubtitleLine]


class SubtitleEditIn(BaseModel):
    """What changes on a line: its text, its times (both together), or both."""

    fr: str | None = Field(None, max_length=500)
    start: float | None = None
    end: float | None = None

    @model_validator(mode="after")
    def _something_changes(self) -> SubtitleEditIn:
        if (self.start is None) != (self.end is None):
            raise ValueError("Indiquez le début et la fin ensemble.")
        if self.fr is None and self.start is None:
            raise ValueError("Rien à modifier : donnez le texte ou les horaires.")
        return self


class SubtitleRestoreIn(BaseModel):
    """A deleted line, put back as it was (the undo of a deletion)."""

    index: int
    nature: Literal["ia", "humain"] = "ia"
    darija: str = ""
    segment_id: int | None = None
    start_ia: float | None = None
    end_ia: float | None = None


class SubtitleNewIn(BaseModel):
    fr: str = Field(max_length=500)
    start: float
    end: float
    restaurer: SubtitleRestoreIn | None = None


class LibrarySoundOut(LibrarySound):
    owner_id: str | None = Field(None, exclude=True)  # internal account id: never in a response (see est_a_moi)
    file_available: bool
    prix_detail: SoundPrice  # `prix` stays the creator's whole number; this is what the buyer sees
    est_a_moi: bool  # the signed-in account published it: the UI shows the creator's actions


class PriceIn(BaseModel):
    prix: int


class EmbargoIn(BaseModel):
    """Seals the film's identity in the registry (first export only). The entry exists from the export either way."""

    motif: str = Field(max_length=500)  # the length rule (≤ 200) is checked by the registry, in French
    date_prevue: date  # the intended release date: the identity is revealed at the latest on that day
    conditions_acceptees: bool = False


class ExportIn(BaseModel):
    total_accepte: int  # the quote's total shown to the user; 409 with the new quote if it changed
    embargo: EmbargoIn | None = None


class ExportFile(BaseModel):
    name: str
    size: int


class RegistreStatut(BaseModel):
    """The project's registry entry, as its owner sees it (the public id is public anyway)."""

    id: str
    lien: str
    publie_le: str  # the day the identity is (or becomes) public
    etat: Literal["scellee", "revelee", "revoquee"]


class ExportOut(BaseModel):
    info: dict  # passport["export"]: video, audio, pistes, fichiers, avertissements, duree_s
    files: list[ExportFile]
    stale: bool  # decisions changed after the last export
    registre: RegistreStatut | None = None


# --- public registry (no session): only what the reference doc says is public ----------------------------

REGISTRY_LIMIT = ("Le registre atteste uniquement de ce qu'Asaru a fait. "
                  "Il ne peut pas prouver qu'un film n'utilise pas d'IA ailleurs, et Asaru ne peut pas détecter à lui "
                  "seul une sortie en dehors de la plateforme. Il enregistre ce que l'outil a vu : il ne peut pas "
                  "savoir ce que l'auteur·rice a retenu en lisant les propositions de l'IA.")


class _Public(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a private field added by mistake fails instead of leaking


class RegistreSon(_Public):
    titre: str
    nature: str
    auteur: str | None
    licence_id: str | None


class RegistreFait(_Public):
    element: str
    mention: str
    detail: str
    ia: bool


class ContributionsIA(_Public):
    """Which kinds of AI contribution the film involved (yes/no): all a sealed entry says about its content."""

    sous_titres: bool
    notes: bool
    sons: bool


class RegistreCardScellee(_Public):
    etat: Literal["scellee"] = "scellee"
    id: str
    exporte_mois: str  # AAAA-MM
    contributions_ia: ContributionsIA
    revelation_prevue: str  # the identity is public on that day at the latest


class RegistreCardRevelee(_Public):
    etat: Literal["revelee", "revoquee"]
    id: str
    titre: str
    cineaste: str | None
    publie_le: str
    nb_sons: int
    usage_ia: bool


class RegistreListOut(_Public):
    items: list[Annotated[RegistreCardScellee | RegistreCardRevelee, Field(discriminator="etat")]]
    page: int
    pages: int
    total: int


class RegistreScelleeOut(_Public):
    """A sealed entry: no title, no filmmaker, no sound, no creator."""

    etat: Literal["scellee"] = "scellee"
    id: str
    exporte_mois: str
    statut: str = "scellée"
    contributions_ia: ContributionsIA
    energie: dict
    empreinte: str  # fingerprint of the kit
    empreintes_precedentes: list[str]  # earlier fingerprints (a re-export never rewrites one silently)
    engagement: str | None  # salted commitment to the public passport; the salt comes with the reveal
    revelation_prevue: str
    declarations: list[str]  # dates of the « non rendu public » declarations
    limite: str = REGISTRY_LIMIT


class RegistreRevoque(_Public):
    motif: str
    public_depuis: str  # the date the film really became public


class RegistreEntryOut(_Public):
    etat: Literal["revelee", "revoquee"]
    id: str
    titre: str
    cineaste: str | None
    publie_le: str
    exporte_le: str
    asaru_version: str
    sons: list[RegistreSon]
    qui_a_fait_quoi: list[RegistreFait]
    energie: dict
    empreinte: str
    empreintes_precedentes: list[str]
    statut: str
    engagement: str | None  # SHA-256 of `sel` + the canonical JSON of the fields it commits to (see the entry page)
    sel: str | None
    declarations: list[str]
    revoque: RegistreRevoque | None = None
    limite: str = REGISTRY_LIMIT


class SignalementIn(BaseModel):
    lien: str = Field(min_length=1, max_length=500)  # where the film was made public
    date_publique: date
    son_id: str | None = Field(None, max_length=100)  # a sound creator names their sound
    public_id: str | None = Field(None, max_length=60)  # the entry, when the reporter knows it
    precisions: str = Field("", max_length=1000)


class SignalementCree(_Public):
    id: int


class MonEntree(BaseModel):
    """An entry of the signed-in account, with what the owner can do about it (never public)."""

    id: str
    lien: str
    titre: str
    etat: Literal["scellee", "revelee", "revoquee"]
    exporte_le: str
    publie_le: str
    echeance: str | None
    plafond_le: str | None
    date_prevue: str | None
    motif: str | None
    derniere_declaration_le: str | None
    jours_restants: int | None  # until the identity is public, while sealed
    action: Literal["renouveler", "declarer"] | None  # possible now (last days before the period ends)
    peut_lever: bool
    revoque_motif: str | None


class ActionEntreeIn(BaseModel):
    date_prevue: date | None = None  # a new intended release date (renew / declare / move it)


class SignalementCandidat(BaseModel):
    id: str
    titre: str
    cineaste: str | None
    etat: Literal["scellee", "revelee", "revoquee"]
    exporte_mois: str
    publie_le: str
    date_prevue: str | None
    motif: str | None
    derniere_declaration_le: str | None


class SignalementAdmin(BaseModel):
    id: int
    created_at: str
    lien: str
    date_publique: str
    son_id: str | None
    public_id: str | None
    precisions: str
    statut: str
    traite_le: str | None
    candidats: list[SignalementCandidat]


class ConfirmerIn(BaseModel):
    public_id: str
    public_depuis: date  # the day the film really became public


class ExportQuoteOut(ExportQuote):
    """The quote plus what the export dialog needs for the embargo choice (only the quote route sends it)."""

    embargo_possible: bool  # no registry entry yet and the account's embargo is not suspended
    embargo_suspendu: bool
    embargo_initial_mois: int
    embargo_plafond_mois: int
    conditions: list[str]


def project_stats(project: Project, points: list[Point]) -> ProjectStats:
    running = next((j.module for j in project.jobs if j.status == "en_cours"), None)
    return ProjectStats(
        jobs_total=len(project.jobs),
        jobs_done=sum(j.status == "termine" for j in project.jobs),
        current_job=running,
        points_total=len(points),
        by_type=dict(Counter(p.type.value for p in points)),
        by_status={s.value: sum(p.status == s for p in points) for s in Status},
        processing_mode=processing_mode(project) if project.providers_used else None,
        exported=project.export_duration_s is not None,
    )


def project_out(project: Project, points: list[Point]) -> ProjectOut:
    return ProjectOut(project=project, stats=project_stats(project, points))
