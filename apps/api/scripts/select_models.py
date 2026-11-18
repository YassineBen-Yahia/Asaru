"""Rank measured model candidates and write the evidence-backed selection report.

Usage: uv run python scripts/select_models.py validation/measurements.json validation/selection.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asaru.evaluation.selection import choose_models  # noqa: E402


def main() -> None:
    source, destination = map(Path, sys.argv[1:3])
    report = choose_models(json.loads(source.read_text(encoding="utf-8")))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
