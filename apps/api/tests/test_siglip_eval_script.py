"""The trained-classifier path of scripts/eval_siglip_concepts.py, on synthetic embeddings (no model download)."""

import sys
import types
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("sklearn")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eval_siglip_concepts as script  # noqa: E402

CONCEPTS = ["a", "b", "rare"]


def _data(n: int):
    rng = np.random.default_rng(0)
    x, labels, groups = [], [], []
    for i in range(n):
        concept = "a" if i % 2 else "b"
        vector = rng.normal(0, 1, 16)
        vector[0 if concept == "a" else 1] += 4
        x.append(vector)
        labels.append(({concept}, set(CONCEPTS) - {concept}))
        groups.append(f"photo{i}")
    return np.array(x), labels, groups


def test_fit_and_score_learns_separable_concepts_and_skips_rare_ones():
    x, labels, groups = _data(60)
    args = types.SimpleNamespace(c=1.0, min_precision=0.9)
    scores, cuts, method = script.fit_and_score(args, x[:50], labels[:50], groups[:50], x[50:], CONCEPTS)
    assert method["a"] == method["b"] == "regression_logistique"
    assert method["rare"].startswith("non appris")
    predicted = [script.detected(s, cuts) for s in scores]
    assert predicted == [labels[50 + i][0] for i in range(10)]
    assert all("rare" not in p for p in predicted)
