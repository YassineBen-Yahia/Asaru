"""Glossary loading and fuzzy matching (Arabic and Latin spellings)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml
from rapidfuzz import fuzz

from asaru.core.schemas import GlossaryEntry

_DIACRITICS = re.compile(r"[ً-ْٰـ]")  # harakat, superscript alef, tatweel
_ARABIC_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})
_LATIN_DIGIT_MAP = str.maketrans({"3": "a", "5": "kh", "7": "h", "9": "q"})


INDEX_NAME = "index.yaml"
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # le glossaire pèse plusieurs Mo
_cache: dict[tuple, list[GlossaryEntry]] = {}


def _read_entries(file: Path) -> list[GlossaryEntry]:
    data = yaml.load(file.read_text(encoding="utf-8"), Loader=_YAML_LOADER) or []
    return [GlossaryEntry.model_validate(d) for d in data]


def _directory_files(directory: Path) -> list[tuple[Path, bool]]:
    """Fichiers actifs du dossier avec leur drapeau `detection`, dans l'ordre du manifeste `index.yaml`.

    Sans manifeste, tous les fichiers .yaml sont chargés et cherchés dans les répliques."""
    index = directory / INDEX_NAME
    if not index.exists():
        return [(f, True) for f in sorted(directory.rglob("*.yaml"))]
    manifest = yaml.safe_load(index.read_text(encoding="utf-8")) or {}
    files = []
    for item in manifest.get("fichiers", []):
        if not item.get("actif", True):
            continue
        file = directory / item["chemin"]
        if not file.exists():
            raise FileNotFoundError(f"Glossaire : fichier du manifeste introuvable : {item['chemin']}")
        files.append((file, bool(item.get("detection", True))))
    return files


def load_glossary(path: Path, tout: bool = False) -> list[GlossaryEntry]:
    """Entrées du glossaire.

    `path` est un fichier .yaml (une liste d'entrées) ou un dossier décrit par son `index.yaml`.
    Par défaut seules les entrées à chercher dans les répliques sont renvoyées ; `tout=True` ajoute celles
    du référentiel (retrouver une entrée par son identifiant : passeport, export, `glossary_ref`).
    Le résultat est gardé en mémoire tant que les fichiers ne changent pas."""
    path = Path(path)
    if not path.exists():
        return []
    files = _directory_files(path) if path.is_dir() else [(path, True)]
    files = [(f, detection) for f, detection in files if tout or detection]
    key = (tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f, _ in files),)
    if key not in _cache:
        entries: list[GlossaryEntry] = []
        seen: dict[str, Path] = {}
        for file, _ in files:
            for entry in _read_entries(file):
                if entry.id in seen:
                    raise ValueError(f"Glossaire : identifiant « {entry.id} » en double ({seen[entry.id].name} "
                                     f"et {file.name}).")
                seen[entry.id] = file
                entries.append(entry)
        if len(_cache) >= 4:  # quelques variantes seulement (détection / tout, fichiers modifiés)
            _cache.clear()
        _cache[key] = entries
    return list(_cache[key])


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = _DIACRITICS.sub("", text).translate(_ARABIC_MAP).translate(_LATIN_DIGIT_MAP)
    text = re.sub(r"([aeiou])\1+", r"\1", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


@dataclass
class Match:
    entry: GlossaryEntry
    form: str
    score: float
    span: tuple[int, int]


def find_in_text(text: str, glossary: list[GlossaryEntry], threshold: float) -> list[Match]:
    """Best match per entry, then drop matches whose span is covered by a longer match
    (so « صحة » inside « يعطيك الصحة » is attributed to Ya3tik essaha, not to Saha)."""
    norm = normalize(text)
    if not norm:
        return []
    best: dict[str, Match] = {}
    for entry in glossary:
        for form in entry.formes:
            f = normalize(form)
            if not f or len(f) > len(norm):
                continue
            if len(f) < 4:  # very short forms: exact word only
                if re.search(rf"(?<!\w){re.escape(f)}(?!\w)", norm):
                    i = norm.index(f)
                    m = Match(entry, form, 100.0, (i, i + len(f)))
                else:
                    continue
            else:
                al = fuzz.partial_ratio_alignment(f, norm)
                if al is None or al.score < threshold:
                    continue
                m = Match(entry, form, al.score, (al.dest_start, al.dest_end))
            cur = best.get(entry.id)
            if cur is None or (m.score, len(f)) > (cur.score, len(normalize(cur.form))):
                best[entry.id] = m

    matches = sorted(best.values(), key=lambda m: -(m.span[1] - m.span[0]))
    kept: list[Match] = []
    for m in matches:
        covered = any(k.span[0] <= m.span[0] and m.span[1] <= k.span[1] for k in kept)
        if not covered:
            kept.append(m)
    return sorted(kept, key=lambda m: m.span[0])
