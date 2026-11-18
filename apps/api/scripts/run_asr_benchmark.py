"""Run the configured ASR model against an approved LinTO manifest."""
from __future__ import annotations

import json
import time
import argparse
from pathlib import Path
import sys

import jiwer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asaru.core.asr import make_asr  # noqa: E402
from asaru.core.config import load_settings  # noqa: E402
from asaru.modules.culture.glossary import normalize  # noqa: E402


def script_of(text: str) -> str:
    return "arabe" if any("\u0600" <= char <= "\u06ff" for char in text) else "latin_ou_autre"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", default="validation/linto_eval_v1/manifest.json")
    parser.add_argument("output", nargs="?", default="validation/linto_eval_v1/asr_results.json")
    parser.add_argument(
        "--model",
        help="ASR model to benchmark. This does not alter the production configuration.",
    )
    parser.add_argument("--provider", help="ASR provider to benchmark (for example faster_whisper).")
    args = parser.parse_args()
    manifest_path = Path(args.manifest)
    output_path = Path(args.output)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if any(item["review_status"] != "approved_by_user" for item in manifest["items"]):
        raise SystemExit("Tous les transcrits doivent être approuvés avant le benchmark.")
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
        reference = item["transcript_source"]
        results.append({"id": item["benchmark_id"], "reference": reference, "hypothesis": hypothesis,
                        "script": script_of(hypothesis), "latency_s": round(time.perf_counter() - started, 3),
                        "wer": round(jiwer.wer(normalize(reference), normalize(hypothesis)), 4),
                        "cer": round(jiwer.cer(normalize(reference), normalize(hypothesis)), 4)})
        print(f"{index}/{len(manifest['items'])}: {item['benchmark_id']}")
    output = {"model": asr.info(), "items": results,
              "summary": {"wer": round(sum(item["wer"] for item in results) / len(results), 4),
                          "cer": round(sum(item["cer"] for item in results) / len(results), 4),
                          "latency_s": round(sum(item["latency_s"] for item in results) / len(results), 3),
                          "scripts": {name: sum(item["script"] == name for item in results)
                                      for name in {item["script"] for item in results}}}}
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
