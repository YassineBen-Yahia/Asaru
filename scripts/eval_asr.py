#!/usr/bin/env python3
"""WER / CER d'une transcription darija contre une référence humaine (jiwer).

  python scripts/eval_asr.py --ref refs/scene1.txt --project <id>
  python scripts/eval_asr.py --ref refs/scene1.txt --hyp hyp.txt

Aucun chiffre n'est inventé : sans référence, le script s'arrête.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings  # noqa: E402
from asaru.core.storage import ProjectRepository  # noqa: E402
from asaru.modules.culture.glossary import normalize  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", required=True, help="transcription de référence (texte, écriture arabe)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--hyp", help="hypothèse (fichier texte)")
    src.add_argument("--project", help="projet ASARU : lit transcript.json")
    ap.add_argument("--json", help="écrit le résultat dans ce fichier")
    args = ap.parse_args(argv)

    try:
        import jiwer
    except ImportError:
        print("jiwer manquant : pip install -e '.[eval]'", file=sys.stderr)
        return 1

    ref = Path(args.ref).read_text(encoding="utf-8")
    if args.hyp:
        hyp, source = Path(args.hyp).read_text(encoding="utf-8"), args.hyp
    else:
        settings = load_settings()
        repo = ProjectRepository(settings.resolve(settings.paths.storage))
        transcript = repo.load_artifact(args.project, "transcript.json")
        if transcript is None:
            print(f"transcript.json absent pour {args.project}", file=sys.stderr)
            return 1
        hyp = " ".join(s["text"] for s in transcript["segments"])
        source = f"{args.project} ({transcript['provider']} / {transcript['model']})"

    r, h = normalize(ref), normalize(hyp)
    if not r:
        print("Référence vide : rien à mesurer.", file=sys.stderr)
        return 1
    result = {"source": source, "reference": args.ref, "wer": round(jiwer.wer(r, h), 4),
              "cer": round(jiwer.cer(r, h), 4), "mots_reference": len(r.split())}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
