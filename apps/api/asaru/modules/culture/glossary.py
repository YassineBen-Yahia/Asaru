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


def load_glossary(path: Path) -> list[GlossaryEntry]:
    if not Path(path).exists():
        return []
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    return [GlossaryEntry.model_validate(d) for d in data]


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
