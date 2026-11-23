"""Load config/settings.yaml into typed settings."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

API_ROOT = Path(__file__).resolve().parents[2]  # apps/api
DEFAULT_CONFIG = API_ROOT / "config" / "settings.yaml"

TRUTHY = {"1", "true", "yes", "oui", "on"}


class Privacy(BaseModel):
    cloud_allowed: bool = True


class Providers(BaseModel):
    asr: str = "groq"
    llm: str = "groq"
    vision: str = "groq"
    audio: str = "ast"
    concepts: str = "off"  # siglip | off — tags beside the vision model (needs the vision-local extra)
    sound_search: str = "keyword"  # semantic | keyword — semantic needs the vision-local extra


class HttpCfg(BaseModel):
    timeout_s: float = 120
    max_retries: int = 4
    backoff_base_s: float = 2.0
    # Only for distributed machines (`distributed.workers`): an unreachable PC is skipped after this delay
    # instead of holding the call for `timeout_s`.
    connect_timeout_s: float = Field(10.0, gt=0)


OLLAMA_PORT = 11434
ENV_OLLAMA_URLS = "ASARU_OLLAMA_URLS"


def normalize_ollama_url(url: str) -> str:
    """Accept what a person types: `100.64.0.2`, `pc:11434`, `http://pc:11434` or the full `/v1` address."""
    url = url.strip().rstrip("/")
    if "://" not in url:
        url = "http://" + url
    scheme, rest = url.split("://", 1)
    host, _, path = rest.partition("/")
    if ":" not in host.rsplit("]", 1)[-1]:  # no port (an IPv6 literal keeps its colons inside brackets)
        host = f"{host}:{OLLAMA_PORT}"
    return f"{scheme}://{host}/{path or 'v1'}"


class WorkerCfg(BaseModel):
    """One machine serving a model role. `parallel`: calls it takes at once (1 = one GPU, one request)."""

    url: str
    name: str = ""
    parallel: int = Field(1, ge=1, le=8)

    @model_validator(mode="before")
    @classmethod
    def _from_text(cls, value):
        if isinstance(value, str):  # « nom=adresse » or just the address
            name, sep, url = value.partition("=")
            return {"name": name.strip(), "url": url} if sep and "://" not in name else {"url": value}
        return value

    @property
    def label(self) -> str:
        if self.name:
            return self.name
        return self.url.split("://", 1)[-1].split("/", 1)[0]


class DistributedCfg(BaseModel):
    """Several machines sharing the calls of one provider (docs/calcul-reparti.md).

    `workers[provider][role]` lists the machines; an empty or missing list means the single
    `endpoints[provider]`, exactly as before (one machine, no pool, no parallel calls)."""

    workers: dict[str, dict[str, list[WorkerCfg]]] = {}
    # Images per vision request (0 = all the keyframes in one request). Small batches can go to
    # different machines at the same time; Groq never takes more than 3.
    vision_batch_size: int = Field(3, ge=0, le=50)
    # A machine that failed is skipped this long (unless every machine is down).
    cooldown_s: float = Field(60.0, ge=0)

    @model_validator(mode="after")
    def _normalize(self) -> DistributedCfg:
        for role_list in self.workers.get("ollama", {}).values():
            for worker in role_list:
                worker.url = normalize_ollama_url(worker.url)
        return self


class Paths(BaseModel):
    storage: Path = Path("storage/projects")
    glossary: Path = Path("data/glossary")  # dossier décrit par index.yaml (un fichier .yaml reste accepté)
    library: Path = Path("data/library/records.yaml")
    library_sounds: Path = Path("data/library/sounds")
    database: Path = Path("storage/asaru.db")
    library_uploads: Path = Path("storage/library")  # sons publiés par leurs créateurs


class PrepareCfg(BaseModel):
    sample_rate: int = 16000
    keyframe_interval_s: float = 8.0
    scene_change_threshold: float = Field(0.30, ge=0.0, le=1.0)
    detail_window_s: float = Field(3.0, gt=0.0, le=15.0)
    keyframe_max_px: int = Field(1024, ge=0)  # longest side of a keyframe; 0 = the film's own size


class AudioCfg(BaseModel):
    top_k: int = Field(5, ge=1, le=20)


class FallbackCfg(BaseModel):
    """Where Groq's LLM and vision calls go when Groq says « wait » (core/fallback.py): off | ollama."""
    provider: str = "off"


class ConceptsCfg(BaseModel):
    """Visual concept tags (SigLIP2) on the keyframes, beside the vision model: core/concepts.py."""
    data: Path = Path("data/vision/concepts.json")  # descriptions and threshold of each concept
    device: str = "cpu"  # the GPU stays for Whisper and Ollama


class SoundSearchCfg(BaseModel):
    """Search of library sounds for a Foley query: modules/foley/search.py."""
    k: int = Field(3, ge=1, le=20)
    # semantic only: a sound less similar than this to the query is not proposed (cosine of the text embeddings).
    min_score: float = Field(0.835, ge=0, le=1)
    device: str = "cpu"


class AsrCfg(BaseModel):
    language: str = "ar"
    chunk_max_mb: float = 24
    # Whisper's native segment scores. Below discard_* no text is emitted; below review_* it is retained
    # but visibly marked for the creator. These defaults must be calibrated again on a larger held-out set.
    discard_avg_logprob: float = -1.5
    review_avg_logprob: float = -0.8
    discard_no_speech_prob: float = 0.6
    review_no_speech_prob: float = 0.3


class SubtitlesCfg(BaseModel):
    max_chars_per_line: int = 42
    max_lines: int = 2
    min_duration_s: float = 1.0
    max_duration_s: float = 6.0
    batch_size: int = 40


class CultureCfg(BaseModel):
    fuzzy_threshold: float = 88
    note_short_max: int = 80


class LibraryCfg(BaseModel):
    max_upload_mb: float = 50


class ExportCfg(BaseModel):
    foley_default_gain_db: float = -6.0


# Modules que l'utilisateur choisit (miroir de SELECTABLE dans core/pipeline.py, qui importe ce fichier).
SELECTABLE_MODULES = {"subtitles", "culture", "foley"}


class PackCfg(BaseModel):
    id: str
    nom: str
    prix: float  # en argent, dans la devise de BillingCfg (provisoire)
    credits: int
    offert_a_l_inscription: bool = False


class GainsCfg(BaseModel):
    taux_conversion: float = 0.075  # argent pour 1 crédit de gains
    seuil_retrait: int = Field(100, ge=1)  # en crédits
    retention_jours: int = 14


def _default_packs() -> list[PackCfg]:
    return [
        PackCfg(id="hobbyist", nom="Hobbyist", prix=0, credits=50, offert_a_l_inscription=True),
        PackCfg(id="indie", nom="Indie Maker", prix=30, credits=400),
        PackCfg(id="studio", nom="Professional Studio", prix=150, credits=2000),
    ]


class BillingCfg(BaseModel):
    devise: str = "TND"
    packs: list[PackCfg] = Field(default_factory=_default_packs)
    analyse_par_minute: dict[str, int] = Field(default_factory=lambda: {"subtitles": 3, "culture": 2, "foley": 2})
    frais_export: int = 5
    prix_max_son: int = 1000
    commission: float = 0.10
    commission_consentement: float = 0.05
    gains: GainsCfg = Field(default_factory=GainsCfg)

    @model_validator(mode="after")
    def _check_coherence(self) -> BillingCfg:
        if set(self.analyse_par_minute) != SELECTABLE_MODULES:
            raise ValueError(
                "Les tarifs d'analyse (billing.analyse_par_minute) doivent couvrir exactement les modules "
                f"{', '.join(sorted(SELECTABLE_MODULES))} dans config/settings.yaml."
            )
        offerts = [p for p in self.packs if p.offert_a_l_inscription]
        if len(offerts) != 1:
            raise ValueError(
                f"Il faut exactement un pack offert à l'inscription (trouvé : {len(offerts)}) "
                "dans config/settings.yaml (section billing.packs)."
            )
        payants = [p for p in self.packs if p.prix > 0 and p.credits > 0]
        if payants:
            moins_cher = min(p.prix / p.credits for p in payants)
            # Égal suffit : acheter des crédits pour les revendre en gains ne rapporte rien, et la commission
            # en fait une perte. Au-dessus, deux comptes fabriqueraient de l'argent (document de référence, § 8.6).
            if self.gains.taux_conversion > moins_cher:
                raise ValueError(
                    f"Le taux de conversion des gains ({self.gains.taux_conversion}) doit être inférieur ou égal "
                    f"au prix du crédit le moins cher ({moins_cher:g}) "
                    "dans config/settings.yaml (section billing.gains)."
                )
        return self

    def pack(self, pack_id: str) -> PackCfg | None:
        return next((p for p in self.packs if p.id == pack_id), None)

    @property
    def signup_pack(self) -> PackCfg:
        return next(p for p in self.packs if p.offert_a_l_inscription)


class AuthCfg(BaseModel):
    session_jours: int = 30
    cookie_secure: bool = False
    # Tentatives limitées (accounts/throttle.py) : au-delà, 429 avec le temps à attendre.
    tentatives_max: int = Field(5, ge=1)  # échecs de connexion par adresse e-mail dans la fenêtre
    tentatives_ip_max: int = Field(20, ge=1)  # échecs de connexion par adresse IP dans la fenêtre
    tentatives_fenetre_min: int = Field(15, ge=1)
    inscriptions_ip_max: int = Field(10, ge=1)  # comptes créés par adresse IP dans la fenêtre
    inscriptions_fenetre_min: int = Field(60, ge=1)


class RegistreCfg(BaseModel):
    # Scellement de l'identité (propositions, faciles à changer) : durées en mois à partir du premier export.
    embargo_initial_mois: int = Field(12, ge=1)
    embargo_renouvellement_mois: int = Field(6, ge=1)
    embargo_plafond_mois: int = Field(24, ge=1)
    declaration_periode_mois: int = Field(12, ge=1)  # durée de chaque période après une déclaration de non-sortie
    fenetre_action_jours: int = Field(60, ge=1)  # renouveler / déclarer : seulement dans ces jours avant l'échéance
    public_base_url: str = "http://localhost:3000"  # base du lien et du QR code du passeport


class Settings(BaseModel):
    privacy: Privacy = Privacy()
    providers: Providers = Providers()
    models: dict[str, dict[str, str]] = {}
    endpoints: dict[str, str] = {}
    distributed: DistributedCfg = Field(default_factory=DistributedCfg)
    http: HttpCfg = HttpCfg()
    paths: Paths = Paths()
    prepare: PrepareCfg = PrepareCfg()
    audio: AudioCfg = AudioCfg()
    concepts: ConceptsCfg = ConceptsCfg()
    sound_search: SoundSearchCfg = SoundSearchCfg()
    fallback: FallbackCfg = FallbackCfg()
    asr: AsrCfg = AsrCfg()
    subtitles: SubtitlesCfg = SubtitlesCfg()
    culture: CultureCfg = CultureCfg()
    export: ExportCfg = ExportCfg()
    library: LibraryCfg = LibraryCfg()
    billing: BillingCfg = Field(default_factory=BillingCfg)
    auth: AuthCfg = AuthCfg()
    registre: RegistreCfg = Field(default_factory=RegistreCfg)

    def model_name(self, provider: str, role: str) -> str:
        try:
            return self.models[provider][role]
        except KeyError as exc:
            raise KeyError(
                f"Aucun modèle « {role} » configuré pour le fournisseur « {provider} » "
                f"dans config/settings.yaml (section models)."
            ) from exc

    def workers(self, provider: str, role: str) -> list[WorkerCfg]:
        """The machines configured for this provider and role; empty = the single `endpoints[provider]`."""
        return list(self.distributed.workers.get(provider, {}).get(role) or [])

    def parallelism(self, provider: str, role: str) -> int:
        """How many calls of this role may run at once: the machines' total capacity, 1 without machines."""
        return max(1, sum(w.parallel for w in self.workers(provider, role)))

    @property
    def fake_mode(self) -> bool:
        """True when ASR and LLM are the canned offline providers (mode simulé)."""
        return self.providers.asr == "fake" and self.providers.llm == "fake"

    def resolve(self, p: Path) -> Path:
        """Paths in the config are relative to apps/api."""
        return p if p.is_absolute() else API_ROOT / p


def load_settings(path: str | Path | None = None) -> Settings:
    load_dotenv(API_ROOT / ".env")
    path = Path(path or os.environ.get("ASARU_CONFIG") or DEFAULT_CONFIG)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    settings = Settings.model_validate(data)
    # Mode simulé : réglage serveur, jamais choisi depuis l'interface.
    if os.environ.get("ASARU_FAKE", "").strip().lower() in TRUTHY:
        settings.providers.asr = settings.providers.llm = "fake"
    apply_ollama_urls(settings, os.environ.get(ENV_OLLAMA_URLS, ""))
    return settings


def apply_ollama_urls(settings: Settings, value: str) -> None:
    """`ASARU_OLLAMA_URLS` (apps/api/.env): the Ollama machines of this computer, for the llm AND vision roles,
    in order of preference, e.g. `pc2=100.64.0.2,louay=localhost`. Empty = settings.yaml is kept."""
    entries = [item.strip() for item in value.split(",") if item.strip()]
    if not entries:
        return
    machines = [WorkerCfg.model_validate(item) for item in entries]
    for machine in machines:
        machine.url = normalize_ollama_url(machine.url)
    roles = settings.distributed.workers.setdefault("ollama", {})
    for role in ("llm", "vision"):
        roles[role] = [m.model_copy() for m in machines]
