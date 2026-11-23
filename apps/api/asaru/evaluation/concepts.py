"""Pure helpers for the concept-detection benchmark (SigLIP2 scores + per-concept thresholds).

No model, no numpy: scores come in as plain floats, so this is tested offline. The scoring mirrors the guided Qwen
benchmark (scripts/eval_tunisian_vision_guide.py) so the two can be compared on the same photos.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence

from asaru.evaluation.vision_guide import concept_metrics


def labelled_sets(item: Mapping, concepts: Iterable[str]) -> tuple[set[str], set[str]]:
    """(present, absent) for one labelled image, limited to the benchmark's concepts.

    An item marked `fully_labelled` was checked for every concept, so whatever is not present is absent. Otherwise
    only the concepts explicitly listed as negative are known to be absent (same rule as the Qwen benchmark).
    """
    allowed = set(concepts)
    present = set(item.get("visible_concepts", [])) & allowed
    if item.get("fully_labelled"):
        return present, allowed - present
    return present, (set(item.get("negative_concepts", [])) & allowed) - present


def score_item(present: set[str], absent: set[str], predicted: set[str]) -> dict:
    """Metrics of one image, counting only the predictions whose truth is known (present or absent)."""
    return concept_metrics(present, predicted & (present | absent))


def summarize(rows: Sequence[Mapping]) -> dict:
    """Micro-averaged precision / recall / F1 over rows carrying `metrics` (tp, fp, fn)."""
    totals = {key: sum(row["metrics"][key] for row in rows) for key in ("tp", "fp", "fn")}
    return {**totals, "items": len(rows), **_prf(totals["tp"], totals["fp"], totals["fn"])}


def _prf(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def per_concept(rows: Sequence[Mapping]) -> dict[str, dict]:
    """Per-concept tp/fp/fn and P/R/F1, from rows carrying `present`, `absent` and `predicted` lists."""
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        present, absent, predicted = set(row["present"]), set(row["absent"]), set(row["predicted"])
        for concept in present | (predicted & absent):
            entry = counts.setdefault(concept, {"tp": 0, "fp": 0, "fn": 0})
            if concept in present:
                entry["tp" if concept in predicted else "fn"] += 1
            else:
                entry["fp"] += 1
    return {concept: {**entry, **_prf(entry["tp"], entry["fp"], entry["fn"])}
            for concept, entry in sorted(counts.items())}


def pick_threshold(scores: Sequence[float], labels: Sequence[bool], min_precision: float) -> float | None:
    """Lowest cut-off whose precision on (scores, labels) is at least `min_precision`, i.e. the best recall.

    A score >= the cut-off counts as « detected ». Returns None when it cannot be chosen from this data: no positive
    or no negative example (any cut-off would look perfect). When no cut-off reaches the target precision, returns
    one just above the highest score, so the concept is never claimed (conservative by design).
    """
    positives = [score for score, label in zip(scores, labels) if label]
    if not positives or len(positives) == len(scores):
        return None
    pairs = sorted(zip(scores, labels), key=lambda pair: -pair[0])
    best: float | None = None
    tp = fp = tp_at_last_cut = 0
    for index, (score, label) in enumerate(pairs):
        tp += label
        fp += not label
        # Only cut between distinct scores: equal scores are all in or all out.
        if index + 1 < len(pairs) and pairs[index + 1][0] == score:
            continue
        # A lower cut that gains no positive only adds false alarms: consider it only when recall grew.
        if tp > tp_at_last_cut and tp / (tp + fp) >= min_precision:
            best = score
        tp_at_last_cut = tp
    return best if best is not None else max(scores) + 1e-6


def thresholds_from(
    examples: Sequence[tuple[Mapping[str, float], set[str], set[str]]],
    concepts: Iterable[str],
    min_precision: float,
) -> dict[str, float]:
    """One cut-off per concept from (scores, present, absent) examples.

    A concept whose own examples cannot fix a cut-off (see pick_threshold) takes the pooled cut-off computed on
    every known (score, label) pair of every concept, so it is still judged on the same scale.
    """
    concepts = list(concepts)
    pooled_scores: list[float] = []
    pooled_labels: list[bool] = []
    own: dict[str, float | None] = {}
    for concept in concepts:
        scores, labels = [], []
        for item_scores, present, absent in examples:
            if concept in present or concept in absent:
                scores.append(item_scores[concept])
                labels.append(concept in present)
        pooled_scores += scores
        pooled_labels += labels
        own[concept] = pick_threshold(scores, labels, min_precision)
    pooled = pick_threshold(pooled_scores, pooled_labels, min_precision)
    fallback = pooled if pooled is not None else 1.0
    return {concept: value if value is not None else fallback for concept, value in own.items()}


def detected(scores: Mapping[str, float], thresholds: Mapping[str, float]) -> set[str]:
    return {concept for concept, cut in thresholds.items() if scores[concept] >= cut}


def bootstrap(rows: Sequence[Mapping], n: int = 2000, seed: int = 0) -> dict[str, list[float]]:
    """95 % interval of micro precision / recall / F1, resampling images with replacement."""
    if not rows:
        return {}
    rng = random.Random(seed)
    samples: dict[str, list[float]] = {"precision": [], "recall": [], "f1": []}
    for _ in range(n):
        drawn = [rows[rng.randrange(len(rows))] for _ in rows]
        stats = summarize(drawn)
        for key in samples:
            samples[key].append(stats[key])
    out = {}
    for key, values in samples.items():
        values.sort()
        out[key] = [round(values[int(0.025 * (n - 1))], 4), round(values[int(0.975 * (n - 1))], 4)]
    return out


def hamming(a: int, b: int) -> int:
    """Bit difference between two perceptual hashes (near-duplicate check between train and test images)."""
    return bin(a ^ b).count("1")
