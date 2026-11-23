"""Run a local vision chat model (Ollama) on the concept benchmark, with the same guided prompt as the Groq Qwen run.

Usage (from apps/api; Ollama running with the model pulled, e.g. `ollama pull qwen3-vl:4b-instruct`):
    python scripts/eval_vlm_concepts.py [--pool-dir validation/tunisia_visual_culture_v2/pool300]
        [--model qwen3-vl:4b-instruct] [--allow-unreviewed] [--v1] [--limit N]
        [--siglip-results validation/tunisia_visual_culture_v2/results/siglip_cv_pool300_unreviewed.json]

Free and local: no image leaves the machine. Scores the pool's concepts (its `concepts` list) on every pool image,
or with --v1 the 26 source photos of tunisia_visual_culture_v1 (then comparable with the Groq Qwen run). The result
file is written after every image; run the same command again to resume. With --siglip-results, prints the
comparison with SigLIP2's out-of-fold predictions on the same images.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import re
import sys
import time
from pathlib import Path

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.evaluation.concepts import bootstrap, labelled_sets, per_concept, score_item, summarize  # noqa: E402

API = Path(__file__).resolve().parents[1]
V1 = API / "validation" / "tunisia_visual_culture_v1"
V2 = API / "validation" / "tunisia_visual_culture_v2"

# Same instructions as scripts/eval_tunisian_vision_guide.py (the Groq Qwen run), so the two are comparable.
INSTRUCTIONS = (
    "You are conservatively detecting visual concepts in one Tunisian-context photograph. "
    "Use ONLY the allowed concepts and their evidence rules below. Do not infer city, identity, religion, "
    "sound, an event, or a cultural fact not visible in pixels. A concept must have direct visual evidence. "
    "Return JSON only with detected_concepts (array), visual_evidence (array), confidence (high/medium/low), "
    "and uncertainties (array).\n\nAllowed concepts:\n"
)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_answer(text: str) -> dict:
    """The model's JSON answer; if it is cut off or malformed, still recover the detected_concepts list.

    An unreadable answer must never pass silently as « nothing detected »: it is flagged `_unparsed`.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    try:
        if start >= 0:
            return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        pass
    match = re.search(r'"detected_concepts"\s*:\s*\[(.*?)\]', text, re.S)
    if match:
        return {"detected_concepts": re.findall(r'"([^"]+)"', match.group(1)), "_unparsed": "salvaged"}
    return {"_unparsed": "no_concept_list"}


def report(rows: list[dict]) -> dict:
    return {"summary": summarize(rows), "ci95": bootstrap(rows), "per_concept": per_concept(rows)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pool-dir", type=Path, default=V2 / "pool300")
    parser.add_argument("--v1", action="store_true", help="les 26 photos sources v1 au lieu du pool")
    # The instruct tag answers directly; `qwen3-vl:4b` is the thinking variant, which spends the answer budget
    # reasoning (think=false is not honoured) and returned empty answers on 272 of 281 images.
    parser.add_argument("--model", default="qwen3-vl:4b-instruct")
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--max-side", type=int, default=768, help="côté le plus long envoyé au modèle (pixels)")
    parser.add_argument("--max-tokens", type=int, default=None, help="longueur maximale de la réponse (aucune)")
    parser.add_argument("--siglip-results", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    guide = load_json(V1 / "cultural_detection_guide.json")["concepts"]
    pool_labels = load_json(args.pool_dir / "labels.json")
    concepts = [c for c in guide if c in set(pool_labels.get("concepts") or guide)]
    if args.v1:
        root = V1
        items = [i for i in load_json(V1 / "labels.json")["items"]
                 if i.get("source_type", "source_photo") == "source_photo"]
    else:
        root = args.pool_dir
        items = pool_labels["items"]
        unreviewed = [i for i in items if i.get("label_status") != "verifie"]
        if unreviewed and not args.allow_unreviewed:
            raise SystemExit(f"{len(unreviewed)} image(s) non relue(s) : relisez-les ou passez --allow-unreviewed.")
        if args.allow_unreviewed:
            items = [{**i, "fully_labelled": True} for i in items]
    items = items[: args.limit] if args.limit else items
    instructions = INSTRUCTIONS + json.dumps({c: guide[c] for c in concepts}, ensure_ascii=False)
    tag = args.model.replace(":", "_").replace("/", "_")
    output = args.output or V2 / "results" / f"vlm_{tag}_{'v1' if args.v1 else args.pool_dir.name}.json"

    rows: list[dict] = []
    if output.exists():
        previous = load_json(output)
        if previous.get("model") == args.model and previous.get("concepts") == concepts:
            rows = previous["rows"]
    done = {r["image"] for r in rows}

    def save(complete: bool) -> dict:
        pool = args.pool_dir.resolve()
        where = pool.relative_to(API) if pool.is_relative_to(API) else pool
        result = {"model": args.model, "runtime": "ollama local", "set": "v1 26 source photos" if args.v1
                  else where.as_posix(), "concepts": concepts,
                  "complete": complete, "unreviewed_labels_used": args.allow_unreviewed and not args.v1,
                  "prompt": "same guided instructions as scripts/eval_tunisian_vision_guide.py, guide limited to "
                            "the scored concepts", "image_max_side_px": args.max_side,
                  "max_answer_tokens": args.max_tokens, "rows": rows, **report(rows),
                  "seconds_per_image": round(sum(r["latency_s"] for r in rows) / len(rows), 2) if rows else None}
        output.parent.mkdir(parents=True, exist_ok=True)
        tmp = output.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(output)
        return result

    with httpx.Client(timeout=args.timeout) as client:
        for number, item in enumerate(items, 1):
            if item["image"] in done:
                continue
            # Full-size Commons originals (e.g. 1280x1920) overflow the default context with the guide and the
            # model then answers nothing: send a rendition whose longest side is --max-side pixels.
            image = Image.open(root / item["image"]).convert("RGB")
            image.thumbnail((args.max_side, args.max_side))
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=90)
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
            body = {"model": args.model, "stream": False, "format": "json", "think": False, "keep_alive": "30m",
                    # num_predict is only sent when asked: with it, Ollama 0.40 answered in ~32 s instead of ~5 s
                    # for the same image and the same short answer (measured on qwen3-vl:4b-instruct).
                    "options": {"temperature": 0, **({"num_predict": args.max_tokens} if args.max_tokens else {})},
                    "messages": [{"role": "user", "content": instructions, "images": [encoded]}]}
            started = time.perf_counter()
            try:
                response = client.post(f"{args.host}/api/chat", json=body)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                save(complete=False)
                raise SystemExit(
                    f"Arrêt sur {item['image']} : {exc}. Relancez la même commande pour reprendre.") from exc
            reply = response.json()
            raw = reply.get("message", {}).get("content", "")
            answer = parse_answer(raw)
            predicted = {c for c in answer.get("detected_concepts", []) if c in concepts}
            present, absent = labelled_sets(item, concepts)
            rows.append({"image": item["image"], "present": sorted(present), "absent": sorted(absent),
                         "predicted": sorted(predicted & (present | absent)),
                         "predicted_unscored": sorted(predicted - present - absent),
                         "metrics": score_item(present, absent, predicted), "answer": answer, "raw": raw,
                         "done_reason": reply.get("done_reason"),
                         "latency_s": round(time.perf_counter() - started, 2)})
            save(complete=False)
            print(f"{number}/{len(items)} {item['image']} ({rows[-1]['latency_s']} s)", flush=True)
    result = save(complete=True)
    summary = result["summary"]
    unparsed = sum(1 for r in rows if r["answer"].get("_unparsed") == "no_concept_list")
    cut = sum(1 for r in rows if r.get("done_reason") == "length")
    print(f"\n{args.model} : précision {summary['precision']:.2f}, rappel {summary['recall']:.2f}, "
          f"F1 {summary['f1']:.2f} sur {summary['items']} images, {result['seconds_per_image']} s/image")
    print(f"Réponses illisibles : {unparsed} ; coupées par la limite de longueur : {cut}")

    if args.siglip_results:
        siglip = load_json(args.siglip_results)
        by_image = {mode: {r["image"]: r for r in siglip["rows"][mode]} for mode in ("zero_shot", "trained")}
        images = [r["image"] for r in rows if r["image"] in by_image["trained"]]
        for name, block in [(args.model, [r for r in rows if r["image"] in by_image["trained"]]),
                            ("SigLIP2 sans entraînement", [by_image["zero_shot"][i] for i in images]),
                            ("SigLIP2 entraîné", [by_image["trained"][i] for i in images])]:
            s, ci = summarize(block), bootstrap(block)
            print(f"  {name:<28} P {s['precision']:.2f}  R {s['recall']:.2f}  F1 {s['f1']:.2f}  "
                  f"({s['items']} images, IC 95 % rappel [{ci['recall'][0]:.2f} ; {ci['recall'][1]:.2f}])")
    print(f"Résultat écrit dans {output}")


if __name__ == "__main__":
    main()
