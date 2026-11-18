"""Metrics for conservative, concept-level guided vision evaluation."""

from __future__ import annotations


def concept_metrics(expected: set[str], predicted: set[str]) -> dict:
    """Score detected visual concepts while preserving false cultural claims."""
    true_positive = len(expected & predicted)
    false_positive = len(predicted - expected)
    false_negative = len(expected - predicted)
    return {
        "tp": true_positive,
        "fp": false_positive,
        "fn": false_negative,
        "precision": round(true_positive / (true_positive + false_positive), 4)
        if true_positive + false_positive else 0.0,
        "recall": round(true_positive / (true_positive + false_negative), 4)
        if true_positive + false_negative else 0.0,
    }
