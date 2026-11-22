"""Run the configured ASR model against an approved LinTO manifest."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import jiwer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asaru.core.asr import make_asr  # noqa: E402
from asaru.core.config import load_settings  # noqa: E402
from asaru.modules.culture.glossary import normalize  # noqa: E402


def script_of(text: str) -> str:
    return "arabe" if any("\u0600" <= char <= "\u06ff" for char in text) else "latin_ou_autre"


def best_window(reference: str, hypothesis: str) -> tuple[str, float, float]:
    """The run of hypothesis words that best matches the reference, and its WER/CER.

    For clips that hold more speech than the reference (derja.ninja reads an entry number, the headword three
    times, then the sentence twice): it scores how well the sentence itself was heard. Optimistic by design
    (the best of the readings); results produced this way say so in `scoring`.
    """
    ref = normalize(reference)
    words = normalize(hypothesis).split()
    size = len(ref.split())
    best = (hypothesis, float(jiwer.wer(ref, normalize(hypothesis) or "\u2205")), 1.0)
    if not words:
        return best
    for length in range(max(1, size - size // 2), min(len(words), size + size // 2 + 1) + 1):
        for start in range(len(words) - length + 1):
            window = " ".join(words[start:start + length])
            score = (float(jiwer.wer(ref, window)), float(jiwer.cer(ref, window)))
            if score < best[1:]:
                best = (window, *score)
    return best


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", default="validation/linto_eval_v1/manifest.json")
    parser.add_argument("output", nargs="?", default="validation/linto_eval_v1/asr_results.json")
    parser.add_argument(
        "--model",
        help="ASR model to benchmark. This does not alter the production configuration.",
    )
    parser.add_argument("--provider", help="ASR provider to benchmark (for example faster_whisper).")
    parser.add_argument("--allow-unreviewed", action="store_true",
                        help="Accept source transcripts nobody on the team reviewed; the results say so.")
    parser.add_argument("--limit", type=int, help="Only the first N clips (smoke test).")
    parser.add_argument("--max-audio-hours", type=float,
                        help="Only the first clips of the manifest up to this much audio (needs `duration_s`).")
    parser.add_argument("--best-window", action="store_true",
                        help="Score the best-matching run of output words (clips longer than their reference).")
    args = parser.parse_args()
    manifest_path = Path(args.manifest)
    output_path = Path(args.output)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if args.limit:
        manifest["items"] = manifest["items"][: args.limit]
    if args.max_audio_hours:
        kept, total = [], 0.0
        for item in manifest["items"]:
            if total >= args.max_audio_hours * 3600:
                break
            kept.append(item)
            total += item["duration_s"]
        manifest["items"] = kept
    statuses = sorted({item["review_status"] for item in manifest["items"]})
    if statuses != ["approved_by_user"] and not args.allow_unreviewed:
        raise SystemExit("Tous les transcrits doivent être approuvés avant le benchmark (ou --allow-unreviewed).")
    settings = load_settings()
    if args.provider:
        settings.providers.asr = args.provider
    if args.model:
        settings.models[settings.providers.asr]["asr"] = args.model
    asr = make_asr(settings)
    results = []
    for index, item in enumerate(manifest["items"], start=1):
        audio = manifest_path.parent / item["audio"]
        started = time.perf_counter()
        segments = asr.transcribe(audio, settings.asr.language)
        hypothesis = " ".join(segment["text"] for segment in segments).strip()
        latency = round(time.perf_counter() - started, 3)
        reference = item["transcript_source"]
        row = {"id": item["benchmark_id"], "reference": reference, "hypothesis": hypothesis,
               "script": script_of(hypothesis), "latency_s": latency, "duration_s": item.get("duration_s"),
               "wer": round(jiwer.wer(normalize(reference), normalize(hypothesis) or "∅"), 4),
               "cer": round(jiwer.cer(normalize(reference), normalize(hypothesis) or "∅"), 4)}
        if args.best_window:
            window, wer, cer = best_window(reference, hypothesis)
            row.update(wer_full=row["wer"], cer_full=row["cer"], window=window, wer=round(wer, 4), cer=round(cer, 4))
        results.append(row)
        print(f"{index}/{len(manifest['items'])}: {item['benchmark_id']} wer={row['wer']}", flush=True)
    output = {"model": asr.info(), "manifest": str(manifest_path), "reference_review": statuses,
              "scoring": "best_window" if args.best_window else "full", "items": results,
              "summary": {"wer": round(sum(item["wer"] for item in results) / len(results), 4),
                          "cer": round(sum(item["cer"] for item in results) / len(results), 4),
                          "latency_s": round(sum(item["latency_s"] for item in results) / len(results), 3),
                          "scripts": {name: sum(item["script"] == name for item in results)
                                      for name in {item["script"] for item in results}}}}
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
