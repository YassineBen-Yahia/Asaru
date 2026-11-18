"""Fournisseurs simulés pour les tests et le mode `--fake`.

Ils permettent d'exercer le pipeline hors ligne. L'analyse sonore et la
recherche de bruitages y reposent sur des données fixes.
"""

from __future__ import annotations

import json
from pathlib import Path

from asaru.core import media
from asaru.core.asr import ASRClient
from asaru.core.audio import AudioRecognizer
from asaru.core.cache import DiskCache
from asaru.core.config import Settings
from asaru.core.llm import LLMClient
from asaru.core.schemas import LibrarySound, SoundEvent
from asaru.core.vision import VisionClient

# (fraction de début, fraction de fin, darija, log-probabilité moyenne, français)
FAKE_SEGMENTS = [
    (0.00, 0.25, "يعطيك الصحة يا خويا، تعبت اليوم", -0.25,
     "Merci pour ton travail, mon frère, tu t'es bien fatigué aujourd'hui"),
    (0.45, 0.70, "إن شاء الله نمشيو للخرجة متاع سيدي بوسعيد", -0.30,
     "Si Dieu le veut, on ira à la Kharja de Sidi Bou Saïd"),
    (0.80, 1.00, "بسم الله، كول البريك قبل ما تبرد", -1.10,
     "Bismillah, mange ta brik avant qu'elle refroidisse"),
]
FAKE_FR = {d: fr for _, _, d, _, fr in FAKE_SEGMENTS}


class FakeASR(ASRClient):
    provider = "fake"

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        self.settings, self.cache, self.model, self.used = settings, cache or DiskCache(None), "simule", False

    def transcribe(self, wav: Path, language: str) -> list[dict]:
        self.used = True
        d = media.duration(Path(wav))
        return [
            {"start": round(a * d, 3), "end": round(b * d, 3), "text": text,
             "avg_logprob": lp, "no_speech_prob": 0.05}
            for a, b, text, lp, _ in FAKE_SEGMENTS
        ]


class FakeVision(VisionClient):
    provider = "fake"

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        self.settings, self.cache, self.model, self.used = settings, cache or DiskCache(None), "simule", False

    def describe(self, images: list[Path]) -> list[str]:
        self.used = True
        return ["Scène tunisienne simulée à analyser." for _ in images]



class FakeAudio(AudioRecognizer):
    provider = "fake"

    def __init__(self, settings: Settings):
        self.settings, self.model, self.used = settings, "simule", False

    def analyze(self, wav: Path, windows: list[dict]) -> list[list[dict]]:
        self.used = True
        return [[] for _ in windows]


class FakeLLM(LLMClient):
    provider = "fake"

    def _model_name(self) -> str:
        return "simule"

    def _chat(self, messages: list[dict], task: str) -> str:
        payload = json.loads(messages[-1]["content"])
        handler = {"subtitles": _fake_subtitles, "culture_notes": _fake_notes,
                   "culture_detect": _fake_detect, "sound_note": _fake_sound_note}[task]
        return json.dumps(handler(payload), ensure_ascii=False)


def _fake_subtitles(payload: dict) -> dict:
    return {"lines": [
        {"segment_id": s["id"], "start": s["start"], "end": s["end"], "darija": s["text"],
         "fr": FAKE_FR.get(s["text"], "[traduction simulée]")}
        for s in payload["segments"]
    ]}


def _fake_notes(payload: dict) -> dict:
    # Reprend les notes du glossaire, comme le demande le fournisseur réel.
    return {"notes": [
        {"item_id": it["item_id"], "note_short": it["glossaire"]["note_courte"],
         "note_long": it["glossaire"]["note_longue"]}
        for it in payload["items"]
    ]}


def _fake_sound_note(payload: dict) -> dict:
    return {"reference": True, "term": payload["titre"],
            "note_short": "Note simulée : référence culturelle à vérifier.",
            "note_long": "(Note simulée pour les tests et la démonstration hors ligne.)"}


def _fake_detect(payload: dict) -> dict:
    refs = []
    for ln in payload["repliques"]:
        if "خويا" in ln["darija"]:
            refs.append({"segment_id": ln["id"], "term": "khouya",
                         "note_short": "« Mon frère » : adresse familière, pas forcément un lien de sang.",
                         "note_long": "Khouya (« mon frère ») s'emploie couramment entre amis ou "
                                      "collègues en Tunisie. (Note simulée pour les tests.)"})
    for ref in refs:
        ref["evidence"] = "Réplique transcrite fournie au détecteur."
    return {"references": refs}


# (fraction de début, fraction de fin, libellé, requête, présent dans l'audio)
FAKE_EVENTS = [
    (0.00, 0.40, "Brouhaha du souk", "souk ambiance foule", False),
    (0.45, 0.60, "Pas sur les pavés", "pas pierre marche", False),
    (0.30, 0.45, "Appel à la prière au loin", "adhan appel priere", True),
    (0.80, 1.00, "Youyous au loin", "youyous zgharit fete", False),
]


def fake_sound_events(duration: float) -> list[SoundEvent]:
    return [
        SoundEvent(start=round(a * duration, 3), end=round(b * duration, 3), label=label,
                   query=query, present_in_audio=present)
        for a, b, label, query, present in FAKE_EVENTS
    ]


def fake_foley_search(query: str, library: dict[str, LibrarySound], k: int = 3) -> list[dict]:
    """Compatibility helper for the simulated manual-suggestion mode."""
    from asaru.modules.foley.search import keyword_search

    return keyword_search(query, library, k)


def fake_sound_suggestions(query: str, library: dict[str, LibrarySound], k: int = 3) -> list:
    """Simulated AI suggestions: the keyword overlap of `fake_foley_search`, each with a canned reason."""
    from asaru.library.suggest import SoundSuggestion

    return [SoundSuggestion(sound_id=hit["library_id"],
                            raison=f"Suggestion simulée : mots communs avec « {query} ».")
            for hit in fake_foley_search(query, library, k)]
