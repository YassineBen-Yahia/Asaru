"""Load config/settings.yaml into typed settings."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel

API_ROOT = Path(__file__).resolve().parents[2]  # apps/api
DEFAULT_CONFIG = API_ROOT / "config" / "settings.yaml"

TRUTHY = {"1", "true", "yes", "oui", "on"}


class Privacy(BaseModel):
    cloud_allowed: bool = True


class Providers(BaseModel):
    asr: str = "groq"
    llm: str = "groq"
    vision: str = "groq"


class HttpCfg(BaseModel):
    timeout_s: float = 120
    max_retries: int = 4
    backoff_base_s: float = 2.0


class Paths(BaseModel):
    storage: Path = Path("storage/projects")
    glossary: Path = Path("data/glossary/tn_culture.yaml")
    library: Path = Path("data/library/records.yaml")
    library_sounds: Path = Path("data/library/sounds")
    database: Path = Path("storage/asaru.db")
    library_uploads: Path = Path("storage/library")  # sons publiés par leurs créateurs


class PrepareCfg(BaseModel):
    sample_rate: int = 16000
    keyframe_interval_s: float = 2.0


class AsrCfg(BaseModel):
    language: str = "ar"
    chunk_max_mb: float = 24
    low_confidence_avg_logprob: float = -0.8
    low_confidence_no_speech_prob: float = 0.6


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
    context_cue_duration_s: float = 3.5
    context_cue_min_gap_s: float = 1.0
    foley_default_gain_db: float = -6.0


class Settings(BaseModel):
    privacy: Privacy = Privacy()
    providers: Providers = Providers()
    models: dict[str, dict[str, str]] = {}
    endpoints: dict[str, str] = {}
    http: HttpCfg = HttpCfg()
    paths: Paths = Paths()
    prepare: PrepareCfg = PrepareCfg()
    asr: AsrCfg = AsrCfg()
    subtitles: SubtitlesCfg = SubtitlesCfg()
    culture: CultureCfg = CultureCfg()
    export: ExportCfg = ExportCfg()
    library: LibraryCfg = LibraryCfg()

    def model_name(self, provider: str, role: str) -> str:
        try:
            return self.models[provider][role]
        except KeyError as exc:
            raise KeyError(
                f"Aucun modèle « {role} » configuré pour le fournisseur « {provider} » "
                f"dans config/settings.yaml (section models)."
            ) from exc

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
    return settings
