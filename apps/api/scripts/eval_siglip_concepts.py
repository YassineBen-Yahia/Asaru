"""Benchmark SigLIP2 concept detection against the guided Qwen run, on the same labelled photos.

Usage (from apps/api, vision-local extra installed, model fetched by scripts/fetch_vision_models.py):

    python scripts/eval_siglip_concepts.py zero-shot
        Step 1. No training. Each concept's score is SigLIP2's text-image score (best of its prompts in
        validation/tunisia_visual_culture_v2/prompts.json). Cut-offs are chosen by leave-one-photo-out on the
        26 real test photos themselves: each photo is judged with cut-offs computed on the 25 others.

    python scripts/eval_siglip_concepts.py trained [--allow-unreviewed]
        Step 2. One logistic regression per concept on the embeddings of the training images
        (validation/tunisia_visual_culture_v2/train/labels.json, fetched by scripts/fetch_commons_concepts.py and
        checked by a person). Cut-offs come from 5-fold out-of-fold predictions on the training set, folds grouped
        by source photo. The test photos are touched once, at the end. Unreviewed training labels are refused unless
        --allow-unreviewed (then every concept not ticked on a draft is taken as absent: noisy, said in the result).

Options: --model <hf id> (default SigLIP2 base), --min-precision 0.9, --device auto|cpu|cuda.

Test set: the 26 source photos of tunisia_visual_culture_v1 (the derived views are never a test). The Qwen baseline
is read from its result file, restricted to the same photos and concepts, and re-scored with the same function.
Results: validation/tunisia_visual_culture_v2/results/siglip_<mode>.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.evaluation.concepts import (  # noqa: E402
    bootstrap,
    detected,
    labelled_sets,
    per_concept,
    score_item,
    summarize,
    thresholds_from,
)

API = Path(__file__).resolve().parents[1]
V1 = API / "validation" / "tunisia_visual_culture_v1"
V2 = API / "validation" / "tunisia_visual_culture_v2"
QWEN = V1 / "qwen_guided_results_40.json"
CACHE = API / ".cache" / "siglip_embeddings.json"
MIN_TRAIN_POSITIVES = 3


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_items() -> list[dict]:
    items = load_json(V1 / "labels.json")["items"]
    return [item for item in items if item.get("source_type", "source_photo") == "source_photo"]


def concept_list() -> list[str]:
    return list(load_json(V1 / "cultural_detection_guide.json")["concepts"])


def row(item: dict, present: set[str], absent: set[str], predicted: set[str], scores: dict | None = None) -> dict:
    out = {"image": item["image"], "present": sorted(present), "absent": sorted(absent),
           "predicted": sorted(predicted & (present | absent)),
           "predicted_unscored": sorted(predicted - present - absent),
           "metrics": score_item(present, absent, predicted)}
    if scores is not None:
        out["scores"] = {concept: round(value, 4) for concept, value in scores.items()}
    return out


def report(rows: list[dict]) -> dict:
    return {"summary": summarize(rows), "ci95": bootstrap(rows), "per_concept": per_concept(rows)}


def qwen_baseline(images: set[str], concepts: list[str]) -> dict | None:
    if not QWEN.exists():
        return None
    data = load_json(QWEN)
    rows = []
    for item in data["items"]:
        if item["image"] not in images:
            continue
        present = set(item["expected_concepts"]) & set(concepts)
        absent = set(item["negative_concepts"]) & set(concepts)
        rows.append(row(item, present, absent, set(item["scoring_prediction"])))
    missing = sorted(images - {r["image"] for r in rows})
    return {"model": data["model"], "result_file": str(QWEN.relative_to(API)).replace("\\", "/"),
            "missing_images": missing, **report(rows)}


def zero_shot_scores(embedder, image_vectors: list[list[float]], prompts: dict[str, list[str]]) -> list[dict]:
    concepts = list(prompts)
    texts = [text for concept in concepts for text in prompts[concept]]
    text_vectors = embedder.embed_texts(texts)
    by_concept: dict[str, list[list[float]]] = {}
    for text_vector, concept in zip(text_vectors, [c for c in concepts for _ in prompts[c]]):
        by_concept.setdefault(concept, []).append(text_vector)
    return [{concept: max(embedder.pair_score(image, text) for text in vectors)
             for concept, vectors in by_concept.items()} for image in image_vectors]


def run_zero_shot(args, embedder, concepts: list[str]) -> dict:
    prompts = load_json(V2 / "prompts.json")["concepts"]
    unknown = set(prompts) ^ set(concepts)
    if unknown:
        raise SystemExit(f"prompts.json et le guide ne listent pas les mêmes concepts : {sorted(unknown)}")
    items = test_items()
    started = time.perf_counter()
    vectors = embed(embedder, [V1 / item["image"] for item in items])
    scores = zero_shot_scores(embedder, vectors, prompts)
    seconds = time.perf_counter() - started
    labels = [labelled_sets(item, concepts) for item in items]
    rows = []
    for index, item in enumerate(items):
        others = [(scores[j], *labels[j]) for j in range(len(items)) if j != index]
        cuts = thresholds_from(others, concepts, args.min_precision)
        rows.append(row(item, *labels[index], detected(scores[index], cuts), scores[index]))
    final_cuts = thresholds_from(list(zip(scores, *zip(*labels))), concepts, args.min_precision)
    return {"siglip": report(rows), "rows": rows, "seconds_per_image": round(seconds / len(items), 3),
            "thresholds_all_photos": {c: round(v, 4) for c, v in final_cuts.items()},
            "threshold_protocol": "leave-one-photo-out on the 26 test photos (cut-offs never see the judged photo, "
                                  "but come from the same small set: indicative, not a held-out score)",
            "prompts": "validation/tunisia_visual_culture_v2/prompts.json"}


def train_items(train_dir: Path, allow_unreviewed: bool) -> list[dict]:
    path = train_dir / "labels.json"
    if not path.exists():
        raise SystemExit(f"{path} est absent : lancez d'abord scripts/fetch_commons_concepts.py puis la relecture.")
    items = load_json(path)["items"]
    unreviewed = [item for item in items if item.get("label_status") != "verifie"]
    if unreviewed and not allow_unreviewed:
        raise SystemExit(f"{len(unreviewed)} image(s) d'entraînement non relue(s) (label_status != verifie). "
                         "Relisez-les (scripts/review_concepts.py) ou passez --allow-unreviewed.")
    if allow_unreviewed:
        items = [{**item, "fully_labelled": True} for item in items]
    return items


def fit_and_score(args, x_fit, fit_labels, fit_groups, x_pred, concepts: list[str]):
    """Train one classifier per concept on (x_fit, fit_labels); return (scores of x_pred, cut-offs, method).

    The cut-offs come from out-of-fold predictions inside the fitting set (folds grouped by source photo), so
    nothing in x_pred is used to choose them. A concept with fewer than MIN_TRAIN_POSITIVES positive or negative
    examples is not learned: score -1 and cut-off 2, i.e. never claimed (counted as missed, not guessed).
    """
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold

    oof = [dict.fromkeys(concepts, 0.0) for _ in fit_labels]
    pred = [dict.fromkeys(concepts, -1.0) for _ in range(len(x_pred))]
    method: dict[str, str] = {}
    for concept in concepts:
        known = [i for i, (present, absent) in enumerate(fit_labels) if concept in present or concept in absent]
        y = np.array([concept in fit_labels[i][0] for i in known], dtype=bool)
        if y.sum() < MIN_TRAIN_POSITIVES or (~y).sum() < MIN_TRAIN_POSITIVES:
            method[concept] = f"non appris (moins de {MIN_TRAIN_POSITIVES} exemples positifs ou négatifs)"
            continue
        method[concept] = "regression_logistique"
        x, g = x_fit[known], [fit_groups[i] for i in known]

        def model():
            return LogisticRegression(C=args.c, class_weight="balanced", max_iter=2000)

        for fit_idx, held_idx in GroupKFold(n_splits=min(5, len(set(g)))).split(x, y, g):
            if len(set(y[fit_idx])) < 2:
                continue
            probabilities = model().fit(x[fit_idx], y[fit_idx]).predict_proba(x[held_idx])[:, 1]
            for local, value in zip(held_idx, probabilities):
                oof[known[local]][concept] = float(value)
        for scores, value in zip(pred, model().fit(x, y).predict_proba(x_pred)[:, 1]):
            scores[concept] = float(value)
    learned = [c for c in concepts if method[c] == "regression_logistique"]
    cuts = thresholds_from([(oof[i], *fit_labels[i]) for i in range(len(fit_labels))], learned, args.min_precision)
    cuts.update({c: 2.0 for c in concepts if c not in learned})
    return pred, cuts, method


def groups_of(items: list[dict]) -> list[str]:
    return [item.get("group") or item.get("source_page") or item["image"] for item in items]


def run_trained(args, embedder, concepts: list[str]) -> dict:
    import numpy as np

    train = train_items(args.train_dir, args.allow_unreviewed)
    test = test_items()
    test_pages = {item["source_page"] for item in test}
    leaked = [item["image"] for item in train if item.get("source_page") in test_pages]
    if leaked:
        raise SystemExit(f"Ces images d'entraînement viennent d'une photo de test : {leaked}")
    x_train = np.array(embed(embedder, [args.train_dir / item["image"] for item in train]))
    started = time.perf_counter()
    x_test = np.array(embed(embedder, [V1 / item["image"] for item in test]))
    seconds = time.perf_counter() - started
    train_labels = [labelled_sets(item, concepts) for item in train]
    test_labels = [labelled_sets(item, concepts) for item in test]
    groups = groups_of(train)
    scores, cuts, method = fit_and_score(args, x_train, train_labels, groups, x_test, concepts)
    rows = [row(item, *test_labels[i], detected(scores[i], cuts), scores[i]) for i, item in enumerate(test)]
    return {"siglip": report(rows), "rows": rows, "seconds_per_image": round(seconds / len(test), 3),
            "thresholds": {c: round(v, 4) for c, v in cuts.items()}, "method_per_concept": method,
            "train": {"items": len(train), "groups": len(set(groups)),
                      "unreviewed_labels_used": args.allow_unreviewed, "regularisation_C": args.c},
            "threshold_protocol": "out-of-fold predictions on the training set (folds grouped by source photo); "
                                  "the test photos are only scored once"}


def run_cv(args, embedder, concepts: list[str]) -> dict:
    """Every pool image judged once by models and cut-offs that never saw it (folds grouped by source photo).

    Two methods on the same folds: zero-shot (prompt scores, cut-offs from the other folds) and the trained
    classifier (fitted and calibrated on the other folds only). Then, as an extra check, both are fitted on the
    whole pool and scored on the 26 v1 photos.
    """
    import numpy as np
    from sklearn.model_selection import GroupKFold

    pool = train_items(args.train_dir, args.allow_unreviewed)
    # A pool built for some concepts only (e.g. an imported set) says which: the others are never labelled there,
    # so they are neither scored nor learned, on the pool or on the v1 photos.
    concepts = load_json(args.train_dir / "labels.json").get("concepts") or concepts
    test = test_items()
    test_pages = {item["source_page"] for item in test}
    if any(item.get("source_page") in test_pages for item in pool):
        raise SystemExit("Le pool contient une photo source du test v1 : retirez-la avant de comparer.")
    prompts = {c: texts for c, texts in load_json(V2 / "prompts.json")["concepts"].items() if c in concepts}
    x_pool = np.array(embed(embedder, [args.train_dir / item["image"] for item in pool]))
    zs_pool = zero_shot_scores(embedder, x_pool.tolist(), prompts)
    labels = [labelled_sets(item, concepts) for item in pool]
    groups = groups_of(pool)
    zs_rows: list[dict] = [{}] * len(pool)
    tr_rows: list[dict] = [{}] * len(pool)
    for number, (fit_idx, held_idx) in enumerate(GroupKFold(n_splits=args.folds).split(x_pool, groups=groups), 1):
        zs_cuts = thresholds_from([(zs_pool[i], *labels[i]) for i in fit_idx], concepts, args.min_precision)
        scores, cuts, _ = fit_and_score(args, x_pool[fit_idx], [labels[i] for i in fit_idx],
                                        [groups[i] for i in fit_idx], x_pool[held_idx], concepts)
        for local, i in enumerate(held_idx):
            zs_rows[i] = {**row(pool[i], *labels[i], detected(zs_pool[i], zs_cuts), zs_pool[i]), "fold": number}
            tr_rows[i] = {**row(pool[i], *labels[i], detected(scores[local], cuts), scores[local]), "fold": number}
        print(f"pli {number}/{args.folds} : {len(held_idx)} image(s) jugée(s)", flush=True)

    # Extra check on the 26 v1 photos: everything fitted on the whole pool.
    x_test = np.array(embed(embedder, [V1 / item["image"] for item in test]))
    zs_test = zero_shot_scores(embedder, x_test.tolist(), prompts)
    test_labels = [labelled_sets(item, concepts) for item in test]
    zs_cuts = thresholds_from([(zs_pool[i], *labels[i]) for i in range(len(pool))], concepts, args.min_precision)
    tr_scores, tr_cuts, method = fit_and_score(args, x_pool, labels, groups, x_test, concepts)
    v1_zs = [row(item, *test_labels[i], detected(zs_test[i], zs_cuts)) for i, item in enumerate(test)]
    v1_tr = [row(item, *test_labels[i], detected(tr_scores[i], tr_cuts)) for i, item in enumerate(test)]

    return {
        "concepts_scored": concepts,
        "pool": {"items": len(pool), "groups": len(set(groups)), "folds": args.folds,
                 "per_concept_positives": {c: sum(c in present for present, _ in labels) for c in concepts},
                 "unreviewed_labels_used": args.allow_unreviewed,
                 "zero_shot": report(zs_rows), "trained": report(tr_rows),
                 "qwen_sample": qwen_on_pool(concepts, {r["image"]: r for r in tr_rows},
                                             {r["image"]: r for r in zs_rows})},
        "v1_26_photos": {"zero_shot": report(v1_zs), "trained": report(v1_tr)},
        "siglip": report(tr_rows),
        "thresholds_whole_pool": {"zero_shot": {c: round(v, 4) for c, v in zs_cuts.items()},
                                  "trained": {c: round(v, 4) for c, v in tr_cuts.items()}},
        "method_per_concept": method,
        "rows": {"zero_shot": zs_rows, "trained": tr_rows},
        "threshold_protocol": "pool: cross-validation grouped by source photo, every image scored once by models and "
                              "cut-offs fitted on the other folds; v1 photos: fitted on the whole pool",
    }


QWEN_SAMPLE = V2 / "qwen_sample"
QWEN_SAMPLE_RESULTS = V2 / "results" / "qwen_sample_results.json"


def make_qwen_sample(args, concepts: list[str]) -> None:
    """Write a folder the existing Qwen script runs on unchanged: a random sample of reviewed pool images.

    Reviewed images are fully labelled, so every concept not visible is written as negative: Qwen is then scored
    on all 18 concepts of each image, exactly like SigLIP2 on the pool.
    """
    import random

    pool = train_items(args.train_dir, args.allow_unreviewed)
    sample = random.Random(args.seed).sample(pool, min(args.sample, len(pool)))
    relative = Path(os.path.relpath(args.train_dir.resolve(), QWEN_SAMPLE.resolve()))
    items = []
    for item in sample:
        present, absent = labelled_sets(item, concepts)
        items.append({**item, "image": (relative / item["image"]).as_posix(), "pool_image": item["image"],
                      "visible_concepts": sorted(present), "negative_concepts": sorted(absent),
                      "source_type": "source_photo"})
    QWEN_SAMPLE.mkdir(parents=True, exist_ok=True)
    labels = {"dataset_name": f"Tunisia Visual Culture v2 pool sample (seed {args.seed})", "items": items}
    (QWEN_SAMPLE / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    guide = (V1 / "cultural_detection_guide.json").read_text(encoding="utf-8")
    (QWEN_SAMPLE / "cultural_detection_guide.json").write_text(guide, encoding="utf-8")
    print(f"{len(items)} image(s) dans {QWEN_SAMPLE}. Lancez (reprise automatique) :\n"
          f"  python scripts/eval_tunisian_vision_guide.py {QWEN_SAMPLE.relative_to(API).as_posix()} "
          f"{QWEN_SAMPLE_RESULTS.relative_to(API).as_posix()}")


def qwen_on_pool(concepts: list[str], trained: dict[str, dict], zero_shot: dict[str, dict]) -> dict | None:
    """Qwen vs SigLIP2 (out-of-fold) on the same sampled pool images, when the Qwen run exists."""
    if not QWEN_SAMPLE_RESULTS.exists():
        return None
    data = load_json(QWEN_SAMPLE_RESULTS)
    sample = {item["image"]: item["pool_image"] for item in load_json(QWEN_SAMPLE / "labels.json")["items"]}
    qwen_rows, tr_rows, zs_rows = [], [], []
    for item in data["items"]:
        pool_image = sample.get(item["image"])
        if pool_image not in trained:
            continue
        present = set(item["expected_concepts"]) & set(concepts)
        absent = set(item["negative_concepts"]) & set(concepts)
        qwen_rows.append(row({"image": pool_image}, present, absent, set(item["scoring_prediction"])))
        tr_rows.append(trained[pool_image])
        zs_rows.append(zero_shot[pool_image])
    return {"model": data["model"], "complete": data.get("complete"), "items": len(qwen_rows),
            "qwen": report(qwen_rows), "siglip_trained_same_images": report(tr_rows),
            "siglip_zero_shot_same_images": report(zs_rows)}


def embed(embedder, paths: list[Path]) -> list[list[float]]:
    from asaru.evaluation.siglip import EmbeddingCache

    return EmbeddingCache(CACHE).images(embedder, paths)


def print_lines(title: str, lines: list[tuple[str, dict]]) -> None:
    print(f"\n{title}\n{'Modèle':<40}{'Précision':>10}{'Rappel':>9}{'F1':>8}  {'images':>6}   IC 95 % rappel")
    for name, block in lines:
        summary, ci = block["summary"], block["ci95"]
        print(f"{name:<40}{summary['precision']:>10.2f}{summary['recall']:>9.2f}{summary['f1']:>8.2f}  "
              f"{summary['items']:>6}   [{ci['recall'][0]:.2f} ; {ci['recall'][1]:.2f}]")


def print_table(result: dict) -> None:
    if result["mode"] == "cv":
        pool = result["pool"]
        print_lines("Pool (validation croisée, chaque image jugée une fois sans avoir été vue)",
                    [("SigLIP2 sans entraînement", pool["zero_shot"]), ("SigLIP2 entraîné", pool["trained"])])
        sample = pool.get("qwen_sample")
        if sample:
            print_lines(f"Échantillon Qwen ({sample['items']} images communes)",
                        [(f"Qwen ({sample['model']})", sample["qwen"]),
                         ("SigLIP2 sans entraînement", sample["siglip_zero_shot_same_images"]),
                         ("SigLIP2 entraîné", sample["siglip_trained_same_images"])])
        v1 = result["v1_26_photos"]
        lines = [("SigLIP2 sans entraînement", v1["zero_shot"]), ("SigLIP2 entraîné", v1["trained"])]
        if result.get("qwen"):
            lines.append((f"Qwen ({result['qwen']['model']})", result["qwen"]))
        print_lines("26 photos v1 (modèles ajustés sur tout le pool)", lines)
    else:
        lines = [("SigLIP2", result["siglip"])]
        if result.get("qwen"):
            lines.append((f"Qwen ({result['qwen']['model']})", result["qwen"]))
        print_lines("26 photos v1", lines)
    print(f"\nPar concept (SigLIP2, {result['mode']}) :")
    for concept, stats in result["siglip"]["per_concept"].items():
        print(f"  {concept:<30} tp {stats['tp']:>2}  fp {stats['fp']:>2}  fn {stats['fn']:>2}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["zero-shot", "trained", "cv", "qwen-sample"])
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--sample", type=int, default=60, help="qwen-sample : nombre d'images tirées du pool")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--model", default=None)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--min-precision", type=float, default=0.9)
    parser.add_argument("--c", type=float, default=1.0, help="régularisation de la régression logistique")
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument("--train-dir", type=Path, default=None,
                        help="dossier des images relues (par défaut train/ pour trained, pool/ pour cv et qwen-sample)")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.train_dir is None:
        args.train_dir = V2 / ("train" if args.mode == "trained" else "pool")

    concepts = concept_list()
    if args.mode == "qwen-sample":
        make_qwen_sample(args, concepts)
        return

    from asaru.evaluation.siglip import DEFAULT_MODEL, SiglipEmbedder

    embedder = SiglipEmbedder(args.model or DEFAULT_MODEL, device=args.device)
    run = {"zero-shot": run_zero_shot, "trained": run_trained, "cv": run_cv}[args.mode]
    body = run(args, embedder, concepts)
    images = {item["image"] for item in test_items()}
    benchmark = ("tunisia_visual_culture_v2 pool (cross-validation) + tunisia_visual_culture_v1 (26 source photos)"
                 if args.mode == "cv" else "tunisia_visual_culture_v1 (26 source photos)")
    result = {
        "benchmark": benchmark,
        "mode": args.mode,
        "model": embedder.model_id,
        "device": embedder.device,
        "min_precision_target": args.min_precision,
        "scoring": "Same as the guided Qwen benchmark: only concepts labelled visible or negative on an image are "
                   "scored; predictions on unlabelled concepts are kept in predicted_unscored, not counted.",
        "limits": ["26 photos: see ci95 before reading a difference as real",
                   "Wikimedia Commons photos may be in SigLIP2's training data (overlap not checked)",
                   "tourist photos, not film keyframes"],
        **body,
        "qwen": qwen_baseline(images, body.get("concepts_scored", concepts)),
    }
    output = args.output or V2 / "results" / f"siglip_{args.mode.replace('-', '_')}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print_table(result)
    print(f"\nRésultat écrit dans {output}")


if __name__ == "__main__":
    main()
