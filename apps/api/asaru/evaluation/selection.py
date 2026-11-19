"""Select validated ASR and vision defaults from measured benchmark results."""

from __future__ import annotations


def _asr(rows: list[dict]) -> dict:
    ranked = sorted(rows, key=lambda row: (row["wer"], row["cer"], row.get("latency_s", float("inf"))))
    eligible = [row for row in ranked if row.get("selection_eligible", True)]
    return {"selected": ranked[0]["model"] if len(eligible) >= 2 else None, "candidates": ranked}


def _vision(rows: list[dict]) -> dict:
    candidates = []
    for row in rows:
        result = dict(row)
        if "precision" in result and "recall" in result:
            precision, recall = result["precision"], result["recall"]
            result["f1"] = round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0
        candidates.append(result)
    ranked = sorted(
        candidates,
        key=lambda row: (
            -row.get("f1", -1),
            -row.get("precision", -1),
            row.get("latency_s", float("inf")),
        ),
    )
    eligible = [row for row in ranked if "f1" in row and row.get("selection_eligible", True)]
    return {"selected": eligible[0]["model"] if len(eligible) >= 2 else None, "candidates": ranked}


def choose_models(measurements: dict) -> dict:
    """Return measured rankings, with an auditable product override when supplied."""
    asr = _asr(measurements.get("asr", []))
    override = measurements.get("decisions", {}).get("asr")
    if override:
        candidate_models = {row["model"] for row in asr["candidates"]}
        if override["selected"] not in candidate_models:
            raise ValueError("ASR product override must name a measured candidate")
        asr.update({
            "selected": override["selected"],
            "selected_by": "product_override",
            "reason": override["reason"],
        })
    return {"asr": asr, "vision": _vision(measurements.get("vision", []))}
