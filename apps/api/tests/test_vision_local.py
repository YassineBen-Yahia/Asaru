"""Concept tags (SigLIP2) beside the vision model, and the semantic search of library sounds.

Every model here is a stand-in: these tests run offline and without the `vision-local` extra.
"""

import logging
from types import SimpleNamespace

import asaru.core.concepts as concepts_mod
import asaru.modules.foley.search as search_mod
from asaru.core.concepts import ConceptTagger, make_concept_tagger
from asaru.core.config import load_settings
from asaru.core.schemas import LibrarySound, Project, SoundEvent
from asaru.modules.base import Context
from asaru.modules.foley.module import FoleyModule
from asaru.modules.foley.search import SemanticSoundSearch, make_sound_search, sound_text
from asaru.modules.sound.module import SoundAnalysisModule, SoundEventsResult
from asaru.modules.sound.prompts import EVENTS_CONCEPTS


class FakeSiglip:
    """Image i matches only the concept `wanted[i]` (score 0.9); every other pair scores 0."""

    def __init__(self, names: list[str], wanted: list[str]):
        self.names, self.wanted = names, wanted

    def embed_texts(self, texts):
        return [[index] for index in range(len(texts))]

    def embed_images(self, images):
        return [[index] for index in range(len(images))]

    def pair_score(self, image, text):
        concept = self.names[text[0] // 3]  # three descriptions per concept in data/vision/concepts.json
        return 0.9 if concept == self.wanted[image[0]] else 0.0


def tagger_for(wanted: list[str]) -> ConceptTagger:
    settings = load_settings()
    tagger = ConceptTagger(settings, embedder=None)
    tagger._embedder = FakeSiglip(list(tagger.concepts), wanted)
    return tagger


def test_tagger_keeps_the_concepts_at_or_above_their_threshold(tmp_path):
    tagger = tagger_for(["mosque", "salt_flat"])
    assert all(len(spec["descriptions"]) == 3 for spec in tagger.concepts.values())
    tags = tagger.tag([tmp_path / "a.jpg", tmp_path / "b.jpg"])
    assert [[t["concept"] for t in frame] for frame in tags] == [["mosque"], ["salt_flat"]]
    assert tags[0][0]["libelle"] == "mosquée" and tags[0][0]["score"] == 0.9
    assert tagger.used and tagger.info()["cloud"] is False
    assert tagger.tag([]) == []


def test_tagger_is_off_in_fake_mode_when_switched_off_or_without_the_extra(monkeypatch):
    settings = load_settings()
    settings.providers.concepts = "off"
    assert make_concept_tagger(settings) is None
    settings.providers.concepts = "siglip"
    settings.providers.asr = settings.providers.llm = "fake"
    assert make_concept_tagger(settings) is None
    settings.providers.asr = settings.providers.llm = "groq"
    monkeypatch.setattr(concepts_mod, "vision_local_available", lambda: False)
    assert make_concept_tagger(settings) is None


class Vision:
    used = True

    def __init__(self, description="Des passants dans une allée couverte."):
        self.description = description

    def describe(self, images):
        return [self.description for _ in images]

    def info(self):
        return {"role": "vision", "provider": "test", "model": "test", "cloud": False}


def sound_ctx(tmp_path, llm, tagger_factory, vision=None):
    (tmp_path / "kf_0001.jpg").write_bytes(b"frame")
    settings = load_settings()
    settings.providers.asr = settings.providers.llm = "ollama"
    return Context(project=Project(id="tags", source_video="v.mp4", duration_s=4),
                   paths=SimpleNamespace(keyframes=tmp_path), settings=settings, logger=logging.getLogger("t"),
                   llm_factory=llm, asr_factory=lambda: None, vision_factory=vision or Vision,
                   concepts_factory=tagger_factory)


def test_sound_analysis_sends_the_tags_beside_the_description(tmp_path):
    seen = {}

    class LLM:
        used = True

        def complete_json(self, task, system, payload, schema):
            seen.update(system=system, image=payload["images"][0])
            return SoundEventsResult(events=[SoundEvent(start=0, end=3, label="Souk", query="souk ambiance",
                                                        present_in_audio=False)])

    ctx = sound_ctx(tmp_path, LLM, lambda: tagger_for(["souk"]))
    SoundAnalysisModule().run(ctx)
    assert seen["image"]["description"] == "Des passants dans une allée couverte."
    assert seen["image"]["visual_concepts"] == ["souk (marché traditionnel)"]
    assert seen["system"].endswith(EVENTS_CONCEPTS)
    observation = ctx.outputs["sound_analysis"]["observations"][0]
    assert observation["visual_concepts"][0]["concept"] == "souk"


def test_without_tagger_the_payload_is_unchanged(tmp_path):
    seen = {}

    class LLM:
        used = True

        def complete_json(self, task, system, payload, schema):
            seen.update(system=system, image=payload["images"][0])
            return SoundEventsResult(events=[])

    ctx = sound_ctx(tmp_path, LLM, lambda: None)
    SoundAnalysisModule().run(ctx)
    assert "visual_concepts" not in seen["image"] and EVENTS_CONCEPTS not in seen["system"]
    assert "visual_concepts" not in ctx.outputs["sound_analysis"]["observations"][0]


def test_a_failing_tagger_never_stops_the_analysis(tmp_path):
    class Broken:
        def tag(self, images):
            raise RuntimeError("modèle introuvable")

    class LLM:
        used = True

        def complete_json(self, task, system, payload, schema):
            assert payload["images"][0]["visual_concepts"] == []
            return SoundEventsResult(events=[])

    ctx = sound_ctx(tmp_path, LLM, Broken)
    SoundAnalysisModule().run(ctx)
    assert ctx.outputs["sound_analysis"]["observations"][0]["visual_concepts"] == []


def test_a_confirmed_souk_tag_lets_the_market_rule_fire_without_changing_the_description(tmp_path):
    class LLM:
        used = True

        def complete_json(self, task, system, payload, schema):
            return SoundEventsResult(events=[])

    ctx = sound_ctx(tmp_path, LLM, lambda: tagger_for(["souk"]))
    SoundAnalysisModule().run(ctx)
    (event,) = ctx.outputs["sound_analysis"]["events"]
    assert event["label"] == "Brouhaha de marché"
    assert event["scene_description"] == "Des passants dans une allée couverte."

    (tmp_path / "x").mkdir()
    no_tags = sound_ctx(tmp_path / "x", LLM, lambda: None)
    SoundAnalysisModule().run(no_tags)
    assert no_tags.outputs["sound_analysis"]["events"] == []


class FakeText:
    """2-d vectors: « market » texts point one way, « sea » texts the other."""
    model_id = "fake-e5"

    def __init__(self):
        self.passage_calls = 0

    @staticmethod
    def _vec(text):
        text = text.lower()
        if "souk" in text or "marché" in text:
            return [1.0, 0.0]
        if "vague" in text or "mer" in text:
            return [0.0, 1.0]
        return [0.6, 0.6]

    def queries(self, texts):
        return [self._vec(t) for t in texts]

    def passages(self, texts):
        self.passage_calls += 1
        return [self._vec(t) for t in texts]


def sound(id, titre, tags):
    return LibrarySound(id=id, fichier=f"{id}.wav", titre=titre, tags=tags, sme_fr=f"[{titre}]")


LIBRARY = {s.id: s for s in [sound("souk", "Souk animé", ["souk", "foule"]),
                             sound("vagues", "Vagues sur la plage", ["mer"]),
                             sound("autre", "Pas sur du gravier", ["pas"])]}


def test_semantic_search_ranks_by_meaning_and_drops_weak_matches(monkeypatch):
    monkeypatch.setattr(search_mod, "_SOUND_VECTORS", {})
    embedder = FakeText()
    search = SemanticSoundSearch(embedder, k=2, min_score=0.7)
    result = search.search("ambiance de marché", LIBRARY)
    assert [c["library_id"] for c in result] == ["souk"]  # « autre » scores 0.6 < 0.7, « vagues » 0
    assert search.used and search.info()["role"] == "recherche_sons"
    search.search("vagues de la mer", LIBRARY)
    assert embedder.passage_calls == 1  # sounds are encoded once
    assert search.search("  ", LIBRARY) == [] and search.search("souk", {}) == []
    assert "Souk animé" in sound_text(LIBRARY["souk"]) and "[Souk animé]" in sound_text(LIBRARY["souk"])


def test_semantic_search_is_off_in_fake_mode_when_keyword_or_without_the_extra(monkeypatch):
    settings = load_settings()
    settings.providers.sound_search = "keyword"
    assert make_sound_search(settings) is None
    settings.providers.sound_search = "semantic"
    settings.providers.asr = settings.providers.llm = "fake"
    assert make_sound_search(settings) is None
    settings.providers.asr = settings.providers.llm = "groq"
    import asaru.core.siglip as siglip_mod
    monkeypatch.setattr(siglip_mod, "vision_local_available", lambda: False)
    assert make_sound_search(settings) is None


def test_foley_uses_the_semantic_search_when_the_pipeline_provides_it(tmp_path, monkeypatch):
    monkeypatch.setattr(search_mod, "_SOUND_VECTORS", {})
    import asaru.modules.foley.module as foley_mod
    monkeypatch.setattr(foley_mod, "load_library", lambda settings: LIBRARY)
    settings = load_settings()
    ctx = Context(project=Project(id="f", source_video="v.mp4", duration_s=10.0), paths=SimpleNamespace(),
                  settings=settings, logger=logging.getLogger("t"), llm_factory=lambda: None,
                  asr_factory=lambda: None,
                  sound_search_factory=lambda: SemanticSoundSearch(FakeText(), k=3, min_score=0.7))
    ctx.outputs["sound_analysis"] = {"events": [
        {"start": 1.0, "end": 2.0, "label": "Marché", "query": "marché animé", "present_in_audio": False}]}
    (point,) = FoleyModule().run(ctx)
    assert point.proposal["chosen"] == "souk"
    assert [c["library_id"] for c in point.proposal["candidates"]] == ["souk"]
