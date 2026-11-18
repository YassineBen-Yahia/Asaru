import sys
from types import ModuleType

from asaru.core.config import load_settings


def test_ast_audio_recognizer_returns_ranked_labels_per_time_window(monkeypatch, tmp_path):
    from asaru.core.audio import make_audio

    calls = []
    soundfile = ModuleType("soundfile")
    soundfile.read = lambda _, dtype: ([0.0] * 16000, 16000)
    transformers = ModuleType("transformers")
    transformers.pipeline = lambda *args, **kwargs: (lambda audio, top_k: calls.append((audio, top_k)) or [
        {"label": "Footsteps", "score": 0.8}, {"label": "Speech", "score": 0.1},
    ])
    monkeypatch.setitem(sys.modules, "soundfile", soundfile)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    s = load_settings()
    s.providers.audio = "ast"
    s.models["ast"] = {"audio": "test/ast", "device": "cpu"}
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"audio")

    result = make_audio(s).analyze(wav, [{"start": 0.0, "end": 1.0}])

    assert result == [[{"label": "Footsteps", "score": 0.8}, {"label": "Speech", "score": 0.1}]]
    assert calls[0][0]["sampling_rate"] == 16000
