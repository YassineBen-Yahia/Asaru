import logging
import sys
from types import ModuleType, SimpleNamespace

import httpx
import pytest

from asaru.core.asr import make_asr
from asaru.core.cache import DiskCache
from asaru.core.config import load_settings
from asaru.core.http import CloudNotAllowedError, ProviderError, request_with_retry
from asaru.core.llm import make_llm
from asaru.core.pipeline import _record_providers
from asaru.core.schemas import Project, SoundEvent
from asaru.core.vision import image_batches, make_vision
from asaru.modules.base import Context
from asaru.modules.culture.module import CultureModule, DetectResult, NotesResult, Reference
from asaru.modules.sound.module import (
    SoundAnalysisModule,
    SoundEventsResult,
    keyframe_windows,
    market_foley_fallback,
)
from asaru.modules.transcription.module import TranscriptionModule


def resp(code, headers=None):
    return httpx.Response(code, headers=headers or {}, json={"ok": code == 200})


def test_backoff_on_429_then_success():
    seq = iter([resp(429), resp(429, {"retry-after": "1"}), resp(200)])
    sleeps = []
    r = request_with_retry(lambda: next(seq), max_retries=4, backoff_base_s=0.5,
                           sleep=sleeps.append)
    assert r.status_code == 200
    assert sleeps == [0.5, 1.0]


def test_backoff_gives_up_after_max_retries():
    sleeps = []
    with pytest.raises(ProviderError):
        request_with_retry(lambda: resp(429), max_retries=4, backoff_base_s=1, sleep=sleeps.append)
    assert sleeps == [1, 2, 4, 8]


def test_client_error_is_not_retried():
    with pytest.raises(ProviderError):
        request_with_retry(lambda: resp(401), sleep=lambda s: pytest.fail("no retry"))


def test_cloud_providers_refuse_when_cloud_disallowed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    s = load_settings()
    s.privacy.cloud_allowed = False
    s.providers.llm = "groq"
    with pytest.raises(CloudNotAllowedError, match="cloud"):
        make_llm(s)


def test_vision_provider_refuses_cloud_when_disallowed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    s = load_settings()
    s.privacy.cloud_allowed = False
    s.providers.vision = "groq"
    with pytest.raises(CloudNotAllowedError, match="cloud"):
        make_vision(s)


def test_fake_vision_is_offline_when_fake_mode_is_enabled(tmp_path):
    s = load_settings()
    s.providers.asr = s.providers.llm = "fake"
    vision = make_vision(s)
    assert vision.describe([tmp_path / "frame.jpg"]) == ["Scène tunisienne simulée à analyser."]
    assert vision.used is True


def test_vision_batches_keyframes_to_the_provider_limit(tmp_path):
    images = [tmp_path / f"kf_{index}.jpg" for index in range(7)]
    assert [len(batch) for batch in image_batches(images, 3)] == [3, 3, 1]


def test_keyframe_windows_only_analyse_short_intervals_around_selected_frames():
    assert keyframe_windows([0.0, 8.0, 12.4], duration=15.0, window_s=3.0) == [
        {"start": 0.0, "end": 3.0},
        {"start": 8.0, "end": 11.0},
        {"start": 12.4, "end": 15.0},
    ]


def test_market_foley_fallback_suggests_crowd_sound_when_stalls_and_people_are_visibly_silent():
    events = market_foley_fallback(
        ["Rue piétonne avec boutiques, étals en plein air et passants."],
        [{"start": 0.0, "end": 3.0}],
        [[{"label": "Speech", "score": 0.77}]],
    )

    assert len(events) == 1
    assert events[0].label == "Brouhaha de marché"
    assert events[0].query == "souk ambiance foule"
    assert events[0].sme_draft == "[Brouhaha de marché]"


def test_visual_foley_fallback_suggests_traffic_for_a_street_with_visible_cars():
    events = market_foley_fallback(
        ["Une rue avec des voitures, un taxi et des passants."],
        [{"start": 4.0, "end": 7.0}],
        [[{"label": "Speech", "score": 0.77}]],
    )

    assert len(events) == 1
    assert events[0].label == "Circulation urbaine"
    assert events[0].query == "rue circulation voitures"
    assert events[0].sme_draft == "[Circulation urbaine]"


def test_visual_foley_fallback_does_not_invent_sound_without_a_scene_cue():
    assert market_foley_fallback(
        ["Un mur blanc sous le soleil."],
        [{"start": 0.0, "end": 3.0}],
        [[]],
    ) == []


def test_faster_whisper_adapter_returns_timestamped_local_segments(monkeypatch, tmp_path):
    monkeypatch.delenv("ASARU_ASR_DEVICE", raising=False)
    monkeypatch.delenv("ASARU_ASR_COMPUTE_TYPE", raising=False)
    calls = {}

    class WhisperModel:
        def __init__(self, model, device, compute_type):
            calls.update(model=model, device=device, compute_type=compute_type)

        def transcribe(self, path, **kwargs):
            calls.update(path=path, **kwargs)
            segment = SimpleNamespace(start=0.0, end=1.5, text="مرحبا", avg_logprob=-0.2, no_speech_prob=0.01)
            return iter([segment]), None

    module = ModuleType("faster_whisper")
    module.WhisperModel = WhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    wav = tmp_path / "clip.wav"
    wav.write_bytes(b"audio")
    s = load_settings()
    s.providers.asr = "faster_whisper"
    s.models["faster_whisper"] = {"asr": "montachouig/whisperX-tunisian", "device": "cuda", "compute_type": "bfloat16"}

    result = make_asr(s).transcribe(wav, "ar")

    assert result == [{"start": 0.0, "end": 1.5, "text": "مرحبا", "avg_logprob": -0.2, "no_speech_prob": 0.01}]
    assert calls == {"model": "montachouig/whisperX-tunisian", "device": "cuda", "compute_type": "bfloat16",
                     "path": str(wav), "language": "ar", "task": "transcribe", "beam_size": 5}


def test_faster_whisper_loads_the_model_once_per_process(monkeypatch, tmp_path):
    monkeypatch.delenv("ASARU_ASR_DEVICE", raising=False)
    monkeypatch.delenv("ASARU_ASR_COMPUTE_TYPE", raising=False)
    loads = []

    class WhisperModel:
        def __init__(self, model, device, compute_type):
            loads.append(model)

        def transcribe(self, path, **kwargs):
            return iter([SimpleNamespace(start=0.0, end=1.0, text="سلام")]), None

    module = ModuleType("faster_whisper")
    module.WhisperModel = WhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    s = load_settings()
    s.providers.asr = "faster_whisper"
    s.models["faster_whisper"] = {"asr": "m", "device": "cpu", "compute_type": "int8"}
    for name in ("a.wav", "b.wav"):  # two different files: the disk cache does not answer
        (tmp_path / name).write_bytes(name.encode())
        make_asr(s).transcribe(tmp_path / name, "ar")

    assert loads == ["m"]


@pytest.fixture
def no_asr_env(monkeypatch):
    monkeypatch.delenv("ASARU_ASR_DEVICE", raising=False)
    monkeypatch.delenv("ASARU_ASR_COMPUTE_TYPE", raising=False)
    return monkeypatch


def test_asr_runtime_auto_takes_the_gpu_when_usable_with_float16_by_default(no_asr_env):
    from asaru.core import gpu

    no_asr_env.setattr(gpu, "cuda_usable", lambda: True)
    assert gpu.resolve_asr_runtime({"device": "auto", "compute_type": "float16"}) == ("cuda", "float16")
    assert gpu.resolve_asr_runtime({}) == ("cuda", "float16")  # defaults: auto + float16


def test_asr_runtime_auto_falls_back_to_cpu_int8_without_a_usable_gpu(no_asr_env):
    from asaru.core import gpu

    no_asr_env.setattr(gpu, "cuda_usable", lambda: False)
    assert gpu.resolve_asr_runtime({"device": "auto", "compute_type": "float16"}) == ("cpu", "int8")
    assert gpu.resolve_asr_runtime({"device": "cpu", "compute_type": "int8_float16"}) == ("cpu", "int8")
    assert gpu.resolve_asr_runtime({"device": "cpu", "compute_type": "float32"}) == ("cpu", "float32")


def test_asr_runtime_env_overrides_settings_for_a_4gb_card(no_asr_env):
    from asaru.core import gpu

    no_asr_env.setattr(gpu, "cuda_usable", lambda: True)
    no_asr_env.setenv("ASARU_ASR_COMPUTE_TYPE", "int8_float16")
    assert gpu.resolve_asr_runtime({"device": "auto", "compute_type": "float16"}) == ("cuda", "int8_float16")
    no_asr_env.setenv("ASARU_ASR_DEVICE", "cpu")
    assert gpu.resolve_asr_runtime({"device": "auto"}) == ("cpu", "int8")
    no_asr_env.setenv("ASARU_ASR_DEVICE", "tpu")
    with pytest.raises(ValueError, match="inconnu"):
        gpu.resolve_asr_runtime({})


def _whisper_that_fails_on_cuda(calls):
    class WhisperModel:
        def __init__(self, model, device, compute_type):
            calls.append((device, compute_type))
            self.device = device

        def transcribe(self, path, **kwargs):
            if self.device == "cuda":
                raise RuntimeError("CUDA failed with error out of memory")
            return iter([SimpleNamespace(start=0.0, end=1.0, text="سلام")]), None

    module = ModuleType("faster_whisper")
    module.WhisperModel = WhisperModel
    return module


@pytest.mark.parametrize("device, falls_back", [("auto", True), ("cuda", False)])
def test_faster_whisper_gpu_failure_retries_on_cpu_only_in_auto(no_asr_env, tmp_path, device, falls_back):
    from asaru.core import gpu

    calls = []
    no_asr_env.setitem(sys.modules, "faster_whisper", _whisper_that_fails_on_cuda(calls))
    no_asr_env.setattr(gpu, "cuda_usable", lambda: True)
    wav = tmp_path / "clip.wav"
    wav.write_bytes(b"audio")
    s = load_settings()
    s.providers.asr = "faster_whisper"
    s.models["faster_whisper"] = {"asr": "m", "device": device, "compute_type": "float16"}

    asr = make_asr(s)
    if falls_back:
        assert asr.transcribe(wav, "ar")[0]["text"] == "سلام"
        assert calls == [("cuda", "float16"), ("cpu", "int8")]
    else:
        with pytest.raises(RuntimeError, match="out of memory"):
            asr.transcribe(wav, "ar")
        assert calls == [("cuda", "float16")]


def test_transcription_hides_low_confidence_segments_and_keeps_medium_for_review(monkeypatch, tmp_path):
    """Low-confidence ASR text must not reach downstream modules or the editor."""
    class ASR:
        provider = "test"
        model = "test"

        def transcribe(self, wav, language):
            return [
                {"start": 0, "end": 1, "text": "fiable", "avg_logprob": -0.2, "no_speech_prob": 0.02},
                {"start": 1, "end": 2, "text": "a verifier", "avg_logprob": -1.0, "no_speech_prob": 0.10},
                {"start": 2, "end": 3, "text": "a cacher", "avg_logprob": -1.8, "no_speech_prob": 0.10},
            ]

    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"audio")
    monkeypatch.setattr("asaru.modules.transcription.module.media.split_audio", lambda *_: [(wav, 0.0)])
    settings = load_settings()
    ctx = Context(project=Project(id="confidence", source_video="v.mp4", duration_s=3),
                  paths=SimpleNamespace(audio=wav, work=tmp_path), settings=settings,
                  logger=logging.getLogger("test"), llm_factory=lambda: None, asr_factory=ASR)

    TranscriptionModule().run(ctx)

    transcript = ctx.outputs["transcription"]
    assert [(segment["text"], segment["confidence"]) for segment in transcript["segments"]] == [
        ("fiable", "high"), ("a verifier", "medium"),
    ]
    assert transcript["omitted_low_confidence"] == [{"start": 2.0, "end": 3.0}]


def test_sound_analysis_uses_vision_and_structured_llm_events(tmp_path):
    class Vision:
        used = True
        def describe(self, images):
            assert images == [tmp_path / "kf_0001.jpg"]
            return ["Une rue animée, sans circulation audible."]
        def info(self):
            return {"role": "vision", "provider": "test", "model": "test", "cloud": False}

    class LLM:
        used = True
        def complete_json(self, task, system, payload, schema):
            assert task == "sound_events" and payload["images"][0]["description"].startswith("Une rue")
            return SoundEventsResult(events=[SoundEvent(
                start=-1, end=99, label="Circulation", query="rue voiture", present_in_audio=False,
            )])
        def info(self):
            return {"role": "llm", "provider": "test", "model": "test", "cloud": False}

    s = load_settings()
    s.providers.asr = s.providers.llm = "ollama"
    (tmp_path / "kf_0001.jpg").write_bytes(b"frame")
    ctx = Context(project=Project(id="sound", source_video="v.mp4", duration_s=2),
                  paths=SimpleNamespace(keyframes=tmp_path), settings=s, logger=logging.getLogger("test"),
                  llm_factory=LLM, asr_factory=lambda: None, vision_factory=Vision)
    SoundAnalysisModule().run(ctx)
    event = ctx.outputs["sound_analysis"]["events"][0]
    assert ctx.outputs["sound_analysis"]["simule"] is False
    assert event["start"] == 0.0 and event["end"] == 2.0


def test_sound_analysis_fuses_audio_evidence_with_each_visual_window(tmp_path):
    class Vision:
        used = True
        def describe(self, images):
            return ["Une ruelle avec une porte en bois."]
        def info(self):
            return {"role": "vision", "provider": "test", "model": "test", "cloud": False}

    class Audio:
        used = True
        def analyze(self, wav, windows):
            assert windows == [{"start": 0.0, "end": 2.0}]
            return [[{"label": "Silence", "score": 0.91}]]
        def info(self):
            return {"role": "audio", "provider": "test", "model": "test", "cloud": False}

    class LLM:
        used = True
        def complete_json(self, task, system, payload, schema):
            assert payload["images"][0]["audio_evidence"] == [{"label": "Silence", "score": 0.91}]
            return SoundEventsResult(events=[SoundEvent(
                start=0, end=2, label="Porte en bois", query="porte bois", present_in_audio=False,
                scene_description="Une porte en bois est visible dans une ruelle calme.", sme_draft="[Porte en bois]",
            )])
        def info(self):
            return {"role": "llm", "provider": "test", "model": "test", "cloud": False}

    s = load_settings()
    (tmp_path / "kf_0001.jpg").write_bytes(b"frame")
    (tmp_path / "audio.wav").write_bytes(b"audio")
    ctx = Context(project=Project(id="fusion", source_video="v.mp4", duration_s=2),
                  paths=SimpleNamespace(keyframes=tmp_path, audio=tmp_path / "audio.wav"), settings=s,
                  logger=logging.getLogger("test"), llm_factory=LLM, asr_factory=lambda: None,
                  vision_factory=Vision, audio_factory=Audio)
    SoundAnalysisModule().run(ctx)
    assert ctx.outputs["sound_analysis"]["events"][0]["sme_draft"] == "[Porte en bois]"


def test_culture_can_offer_a_grounded_note_from_a_visual_or_audio_observation(tmp_path):
    class LLM:
        used = True

        def complete_json(self, task, system, payload, schema):
            assert task == "culture_detect"
            assert payload["observations"][0]["id"] == "scene_001"
            return DetectResult(references=[Reference(
                context_id="scene_001", term="appel Ã  la priÃ¨re",
                note_short="RepÃ¨re sonore religieux Ã  contextualiser.",
                note_long="L'appel Ã  la priÃ¨re rythme la vie quotidienne.",
                evidence="Label audio : adhan.",
            )])

    ctx = Context(project=Project(id="culture-scene", source_video="v.mp4", duration_s=4),
                  paths=SimpleNamespace(), settings=load_settings(), logger=logging.getLogger("test"),
                  llm_factory=LLM, asr_factory=lambda: None)
    ctx.outputs = {
        "transcription": {"segments": []},
        "sound_analysis": {"observations": [{
            "id": "scene_001", "start": 1.0, "end": 4.0,
            "scene_description": "Minaret visible.", "audio_evidence": [{"label": "adhan", "score": 0.9}],
        }]},
    }

    points = CultureModule().run(ctx)

    assert CultureModule.requires == ["transcription", "sound_analysis"]
    assert points[0].start == 1.0 and points[0].proposal["evidence"] == "Label audio : adhan."


def test_provider_passport_records_the_audio_classifier_when_used(settings):
    project = Project(id="audio-passport", source_video="video.mp4")

    class Audio:
        used = True

        @staticmethod
        def info():
            return {"role": "audio", "provider": "ast", "model": "test-audioset", "cloud": False}

    ctx = type("ContextWithAudio", (), {"_asr": None, "_llm": None, "_vision": None, "_audio": Audio()})()

    _record_providers(project, ctx)

    assert project.providers_used == [
        {"role": "audio", "provider": "ast", "model": "test-audioset", "cloud": False}
    ]


def test_llm_cache_avoids_second_call(tmp_path):
    s = load_settings()
    s.providers.llm = "fake"
    llm = make_llm(s, DiskCache(tmp_path))
    payload = {"items": [{"item_id": "a", "glossaire": {"note_courte": "c", "note_longue": "l"}}]}
    a = llm.complete_json("culture_notes", "sys", payload, NotesResult)
    b = llm.complete_json("culture_notes", "sys", payload, NotesResult)
    assert a == b and llm.n_calls == 1


def test_invalid_json_is_retried_once(tmp_path):
    s = load_settings()
    s.providers.llm = "fake"
    llm = make_llm(s)
    answers = iter(['pas du json', '{"notes": []}'])
    llm._chat = lambda messages, task: next(answers)
    assert llm.complete_json("t", "sys", {"x": 1}, NotesResult).notes == []
    llm2 = make_llm(s)
    llm2._chat = lambda messages, task: "toujours pas"
    with pytest.raises(ProviderError):
        llm2.complete_json("t", "sys", {"x": 2}, NotesResult)
