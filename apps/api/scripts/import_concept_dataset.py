"""Import an external Commons concept dataset (labels.json + images/) as a pool for eval_siglip_concepts.py cv.

Usage (from apps/api):
    python scripts/import_concept_dataset.py <source_dir> [--out validation/tunisia_visual_culture_v2/pool300]

Expects <source_dir>/labels.json with items {image_path, concepts, source.commons_file_page, source.author,
license.short_name, provenance.selection_query_label, split, review_status}. Copies the images (the source folder is
never modified) and writes <out>/labels.json in the pool format. Labels stay drafts (`label_status: a_verifier`)
whatever the source says, until checked with scripts/review_concepts.py. Any item whose Commons page is a source
photo of tunisia_visual_culture_v1 (the 26-photo test) is left out and listed, so it cannot leak into training.
The pool's concepts are the ones the source labels, written as `concepts`: only those are scored on the pool.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from html import unescape
from pathlib import Path
from urllib.parse import unquote

API = Path(__file__).resolve().parents[1]
V1 = API / "validation" / "tunisia_visual_culture_v1"
V2 = API / "validation" / "tunisia_visual_culture_v2"


def page_key(url: str) -> str:
    """Comparable form of a Commons file page URL (scheme, query string, %-escapes and case ignored)."""
    return unquote(url.split("?")[0]).split("://")[-1].replace("_", " ").lower()


def plain(html: str | None) -> str | None:
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", html or ""))).strip()
    return text or None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=V2 / "pool300")
    args = parser.parse_args()

    source = json.loads((args.source / "labels.json").read_text(encoding="utf-8"))
    test_pages = {page_key(item["source_page"]) for item in
                  json.loads((V1 / "labels.json").read_text(encoding="utf-8"))["items"]}
    guide = set(json.loads((V1 / "cultural_detection_guide.json").read_text(encoding="utf-8"))["concepts"])
    (args.out / "images").mkdir(parents=True, exist_ok=True)
    items, left_out = [], []
    for raw in source["items"]:
        page = raw["source"]["commons_file_page"]
        if page_key(page) in test_pages:
            left_out.append(raw["image_path"])
            continue
        unknown = set(raw["concepts"]) - guide
        if unknown:
            raise SystemExit(f"{raw['image_path']} : concepts absents du guide v1 {sorted(unknown)}")
        name = Path(raw["image_path"]).name
        shutil.copy2(args.source / raw["image_path"], args.out / "images" / name)
        items.append({
            "image": f"images/{name}", "source_title": raw["source"].get("title", "").removeprefix("File:"),
            "source_page": page, "license": raw["license"]["short_name"], "author": plain(raw["source"].get("author")),
            "query": raw.get("provenance", {}).get("selection_query_label"), "found_for": raw["concepts"][0],
            "visible_concepts": sorted(raw["concepts"]), "negative_concepts": [], "fully_labelled": False,
            "label_status": "a_verifier", "group": page, "source_split": raw.get("split"),
        })
    concepts = sorted({c for item in items for c in item["visible_concepts"]})
    labels = {"dataset_name": source.get("dataset_name", "imported pool"), "imported_from": args.source.name,
              "note": "Query labels only, not visual ground truth, until label_status is verifie.",
              "concepts": concepts, "left_out_as_v1_test_photos": left_out, "items": items}
    (args.out / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(items)} image(s) importée(s) dans {args.out}, {len(concepts)} concepts : {', '.join(concepts)}")
    print(f"Écartées (photos du test v1) : {left_out or 'aucune'}")


if __name__ == "__main__":
    main()
