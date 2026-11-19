from asaru.evaluation.vision_guide import concept_metrics


def test_concept_metrics_counts_true_positive_false_positive_and_false_negative():
    result = concept_metrics(
        expected={"mosque", "medina_architecture"},
        predicted={"mosque", "souk"},
    )
    assert result == {"tp": 1, "fp": 1, "fn": 1, "precision": 0.5, "recall": 0.5}
