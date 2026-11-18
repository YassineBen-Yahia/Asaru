"""Select validated ASR and vision defaults from measured benchmark results."""

from __future__ import annotations


def _asr(rows: list[dict]) -> dict:
    ranked = sorted(rows, key=lambda row: (row["wer"], row["cer"], row.get("latency_s", float("inf"))))
    return {"selected": ranked[0]["model"] if ranked else None, "candidates": ranked}


def _vision(rows: list[dict]) -> dict:
    candidates = []
    for row in rows:
        result = dict(row)
        precision, recall = result["precision"], result["recall"]
        result["f1"] = round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0
        candidates.append(result)
    ranked = sorted(candidates, key=lambda row: (-row["f1"], -row["precision"], row.get("latency_s", float("inf"))))
    return {"selected": ranked[0]["model"] if ranked else None, "candidates": ranked}


def choose_models(measurements: dict) -> dict:
    """Return rankings; absence of measurements is deliberately not a model choice."""
    return {"asr": _asr(measurements.get("asr", [])), "vision": _vision(measurements.get("vision", []))}
