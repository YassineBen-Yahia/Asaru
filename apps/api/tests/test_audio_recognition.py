import sys
from types import ModuleType

import pytest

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


def test_yamnet_recognizer_returns_ranked_audioset_labels(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")  # YAMNet needs the yamnet extra (numpy comes with it)

    from asaru.core.audio import make_audio

    classes = tmp_path / "yamnet_class_map.csv"
    classes.write_text("index,mid,display_name\n0,/m/car,Car\n1,/m/crowd,Crowd\n", encoding="utf-8")

    model_path = tmp_path / "yamnet.onnx"
    model_path.write_bytes(b"model")

    class Session:
        def __init__(self, path, providers):
            assert path == str(model_path)
            assert providers == ["CPUExecutionProvider"]

        def run(self, _, inputs):
            assert inputs["waveform"].dtype == np.float32
            return [np.array([[0.2, 0.8], [0.4, 0.6]], dtype=np.float32)]

    soundfile = ModuleType("soundfile")
    soundfile.read = lambda _, dtype: (np.zeros(8000, dtype=np.float32), 8000)
    onnxruntime = ModuleType("onnxruntime")
    onnxruntime.InferenceSession = Session
    monkeypatch.setitem(sys.modules, "soundfile", soundfile)
    monkeypatch.setitem(sys.modules, "onnxruntime", onnxruntime)
    s = load_settings()
    s.providers.audio = "yamnet"
    s.models["yamnet"] = {"audio": str(model_path), "device": "cpu"}
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"audio")

    result = make_audio(s).analyze(wav, [{"start": 0.0, "end": 1.0}])

    assert result == [[{"label": "Crowd", "score": 0.7}, {"label": "Car", "score": 0.3}]]
