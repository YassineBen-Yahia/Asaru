"""Offline tests of the concept-benchmark helpers (no model, no torch)."""

from asaru.evaluation.concepts import (
    bootstrap,
    detected,
    hamming,
    labelled_sets,
    per_concept,
    pick_threshold,
    score_item,
    summarize,
    thresholds_from,
)

CONCEPTS = ["mosque", "souk", "salt_flat"]


def test_labelled_sets_only_trusts_listed_negatives_unless_fully_labelled():
    item = {"visible_concepts": ["mosque", "minaret"], "negative_concepts": ["souk"]}
    assert labelled_sets(item, CONCEPTS) == ({"mosque"}, {"souk"})
    assert labelled_sets({**item, "fully_labelled": True}, CONCEPTS) == ({"mosque"}, {"souk", "salt_flat"})


def test_score_item_ignores_predictions_on_unlabelled_concepts():
    metrics = score_item({"mosque"}, {"souk"}, {"mosque", "salt_flat"})
    assert (metrics["tp"], metrics["fp"], metrics["fn"]) == (1, 0, 0)
    assert score_item({"mosque"}, {"souk"}, {"souk"})["fp"] == 1


def test_pick_threshold_takes_the_lowest_cut_meeting_precision():
    scores = [0.9, 0.8, 0.7, 0.6, 0.5]
    labels = [True, True, False, True, False]
    # cut 0.8: 2/2; cut 0.6: 3/4 = 0.75
    assert pick_threshold(scores, labels, 0.9) == 0.8
    assert pick_threshold(scores, labels, 0.75) == 0.6


def test_pick_threshold_never_claims_when_target_is_unreachable():
    cut = pick_threshold([0.9, 0.5], [False, True], 0.9)
    assert cut > 0.9


def test_pick_threshold_does_not_lower_the_cut_for_negatives_only():
    # Going down to 0.4 adds a negative and no positive: stay at 0.8.
    assert pick_threshold([0.8, 0.4], [True, False], 0.5) == 0.8


def test_pick_threshold_needs_both_classes():
    assert pick_threshold([0.9, 0.8], [True, True], 0.9) is None
    assert pick_threshold([0.9, 0.8], [False, False], 0.9) is None


def test_ties_are_all_in_or_all_out():
    assert pick_threshold([0.7, 0.7, 0.2], [True, False, False], 0.9) > 0.7


def test_thresholds_fall_back_to_the_pooled_cut():
    examples = [
        ({"mosque": 0.9, "souk": 0.3, "salt_flat": 0.95}, {"mosque"}, {"souk"}),
        ({"mosque": 0.2, "souk": 0.8, "salt_flat": 0.1}, {"souk"}, {"mosque"}),
    ]
    cuts = thresholds_from(examples, CONCEPTS, 0.9)
    assert cuts["mosque"] == 0.9 and cuts["souk"] == 0.8
    # salt_flat is never labelled: pooled cut over mosque + souk pairs.
    assert cuts["salt_flat"] == 0.8
    assert detected({"mosque": 0.95, "souk": 0.1, "salt_flat": 0.85}, cuts) == {"mosque", "salt_flat"}


def test_summaries_per_concept_and_bootstrap():
    rows = [
        {"present": ["mosque"], "absent": ["souk"], "predicted": ["mosque"],
         "metrics": score_item({"mosque"}, {"souk"}, {"mosque"})},
        {"present": ["souk"], "absent": ["mosque"], "predicted": ["mosque"],
         "metrics": score_item({"souk"}, {"mosque"}, {"mosque"})},
    ]
    assert summarize(rows)["precision"] == 0.5 and summarize(rows)["recall"] == 0.5
    stats = per_concept(rows)
    assert stats["mosque"] == {"tp": 1, "fp": 1, "fn": 0, "precision": 0.5, "recall": 1.0, "f1": 0.6667}
    assert stats["souk"]["fn"] == 1
    low, high = bootstrap(rows, n=200)["recall"]
    assert 0.0 <= low <= 0.5 <= high <= 1.0
    assert bootstrap([]) == {}


def test_hamming():
    assert hamming(0b1011, 0b0001) == 2
