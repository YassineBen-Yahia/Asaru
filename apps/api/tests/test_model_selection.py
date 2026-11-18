from asaru.evaluation.selection import choose_models


def test_choose_models_prefers_lowest_asr_error_and_highest_vision_f1():
    report = choose_models({
        "asr": [
            {"model": "whisper-large-v3", "wer": 0.18, "cer": 0.09, "latency_s": 3.0},
            {"model": "whisper-large-v3-turbo", "wer": 0.12, "cer": 0.08, "latency_s": 1.0},
        ],
        "vision": [
            {"model": "scout", "precision": 0.90, "recall": 0.50, "latency_s": 1.0},
            {"model": "qwen", "precision": 0.80, "recall": 0.80, "latency_s": 1.2},
        ],
    })

    assert report["asr"]["selected"] == "whisper-large-v3-turbo"
    assert report["vision"]["selected"] == "qwen"
    assert report["vision"]["candidates"][1]["f1"] == 0.6429


def test_choose_models_refuses_to_select_without_measurements():
    report = choose_models({"asr": [], "vision": []})
    assert report["asr"]["selected"] is None
    assert report["vision"]["selected"] is None
