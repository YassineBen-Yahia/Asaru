"""Evaluate Qwen with the Tunisia Visual Culture Starter Set as prompt-time guidance."""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings  # noqa: E402
from asaru.core.http import request_with_retry  # noqa: E402
from asaru.core.llm import groq_key, require_cloud  # noqa: E402
from asaru.evaluation.vision_guide import concept_metrics  # noqa: E402


def _json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "tunisia_visual_culture_dataset")
    output = Path(sys.argv[2] if len(sys.argv) > 2 else "validation/tunisia_visual_culture_v1/qwen_guided_results.json")
    labels = json.loads((root / "labels.json").read_text(encoding="utf-8"))
    guide = json.loads((root / "cultural_detection_guide.json").read_text(encoding="utf-8"))
    settings = load_settings()
    require_cloud(settings, "groq")
    model = settings.model_name("groq", "vision")
    concepts = guide["concepts"]
    instructions = (
        "You are conservatively detecting visual concepts in one Tunisian-context photograph. "
        "Use ONLY the allowed concepts and their evidence rules below. Do not infer city, identity, religion, "
        "sound, an event, or a cultural fact not visible in pixels. A concept must have direct visual evidence. "
        "Return JSON only with detected_concepts (array), visual_evidence (array), confidence (high/medium/low), "
        "and uncertainties (array).\n\nAllowed concepts:\n" + json.dumps(concepts, ensure_ascii=False)
    )
    results = []
    url = settings.endpoints["groq"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {groq_key()}"}
    with httpx.Client(timeout=settings.http.timeout_s) as client:
        for item in labels["items"]:
            image = root / item["image"]
            encoded = base64.b64encode(image.read_bytes()).decode("ascii")
            started = time.perf_counter()
            body = {
                    "model": model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": [
                        {"type": "text", "text": instructions},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
                    ]}],
                }
            response = request_with_retry(
                lambda: client.post(url, headers=headers, json=body),
                max_retries=settings.http.max_retries,
                backoff_base_s=settings.http.backoff_base_s,
            )
            prediction = _json(response.json()["choices"][0]["message"]["content"])
            expected = set(item["visible_concepts"]) & set(concepts)
            negative = set(item.get("negative_concepts", [])) & set(concepts)
            predicted = set(prediction.get("detected_concepts", [])) & set(concepts)
            # Labels do not claim that every unlisted concept is absent. Only score concepts
            # explicitly labelled visible or negative for this image.
            scoring_prediction = predicted & (expected | negative)
            results.append({
                "image": item["image"],
                "expected_concepts": sorted(expected),
                "negative_concepts": sorted(negative),
                "prediction": prediction,
                "scoring_prediction": sorted(scoring_prediction),
                "metrics": concept_metrics(expected, scoring_prediction),
                "latency_s": round(time.perf_counter() - started, 3),
                "source_type": item.get("source_type", "source_photo"),
                "label_confidence": item.get("label_confidence", "unspecified"),
            })
            time.sleep(2)

    def summarize(rows: list[dict]) -> dict:
        totals = {key: sum(row["metrics"][key] for row in rows) for key in ("tp", "fp", "fn")}
        precision = totals["tp"] / (totals["tp"] + totals["fp"]) if totals["tp"] + totals["fp"] else 0
        recall = totals["tp"] / (totals["tp"] + totals["fn"]) if totals["tp"] + totals["fn"] else 0
        return {**totals, "items": len(rows), "precision": round(precision, 4), "recall": round(recall, 4),
                "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0,
                "latency_s": round(sum(row["latency_s"] for row in rows) / len(rows), 3)}

    source_rows = [row for row in results if row["source_type"] == "source_photo"]
    summary = {"all_40": summarize(results), "independent_source_photos": summarize(source_rows),
               "derived_variants": summarize([row for row in results if row["source_type"] != "source_photo"]),
               "scoring_note": "Only concepts explicitly labelled visible or negative are scored."}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"model": model, "dataset": labels["dataset_name"], "items": results, "summary": summary},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
