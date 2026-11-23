"""Draft the SigLIP2 training set from Wikimedia Commons (step 2 of the concept benchmark).

Usage (from apps/api, vision-local extra installed):
    python scripts/fetch_commons_concepts.py [--per-concept 25] [--decoys-per-query 4] [--out DIR]

Searches Commons with the queries of validation/tunisia_visual_culture_v2/sources.json, keeps freely licensed
photos (licence, author and source page recorded per image), downloads a 640 px rendition and writes draft labels to
<out>/labels.json (default validation/tunisia_visual_culture_v2/train). Every draft says `label_status: a_verifier`:
the concept it was found for is a guess until a person checks every concept (scripts/review_concepts.py).

Never takes a test photo: any image from a source page of tunisia_visual_culture_v1, or that looks like one of its
40 images (perceptual hash), is skipped, as are near-duplicates of images already kept. Run again to add more:
pages already in labels.json are skipped.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time
from html import unescape
from pathlib import Path

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.http import ProviderError, request_with_retry  # noqa: E402
from asaru.evaluation.concepts import hamming  # noqa: E402

API = Path(__file__).resolve().parents[1]
V1 = API / "validation" / "tunisia_visual_culture_v1"
V2 = API / "validation" / "tunisia_visual_culture_v2"
COMMONS = "https://commons.wikimedia.org/w/api.php"
# Generic client name: no personal contact detail is sent.
HEADERS = {"User-Agent": "AsaruBenchmark/0.1 (concept-detection evaluation script)"}
NEAR_DUPLICATE_BITS = 6


def dhash(image: Image.Image) -> int:
    small = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = small.tobytes()  # one byte per pixel in mode "L", row by row
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (pixels[row * 9 + col] > pixels[row * 9 + col + 1])
    return bits


def licence_ok(name: str, allowed: list[str]) -> bool:
    upper = name.upper()
    if "NC" in upper.split() or "ND" in upper.split() or "-NC" in upper or "-ND" in upper:
        return False
    return any(upper.startswith(prefix.upper()) for prefix in allowed)


def plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", html or ""))).strip()


def search(client: httpx.Client, query: str, limit: int, offset: int) -> list[dict]:
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrsearch": query,
              "gsrlimit": limit, "gsroffset": offset, "prop": "imageinfo",
              "iiprop": "url|extmetadata|mime", "iiurlwidth": 640}
    # Commons answers 429 to fast clients: back off (Retry-After honoured) and pace the searches.
    response = request_with_retry(lambda: client.get(COMMONS, params=params), max_retries=6, backoff_base_s=5.0)
    time.sleep(1.0)
    pages = response.json().get("query", {}).get("pages", {})
    return sorted(pages.values(), key=lambda page: page.get("index", 0))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-concept", type=int, default=25)
    parser.add_argument("--decoys-per-query", type=int, default=4)
    parser.add_argument("--out", type=Path, default=V2 / "train")
    args = parser.parse_args()

    sources = json.loads((V2 / "sources.json").read_text(encoding="utf-8"))
    allowed = sources["licences_allowed"]
    v1_items = json.loads((V1 / "labels.json").read_text(encoding="utf-8"))["items"]
    test_pages = {item["source_page"] for item in v1_items}
    test_hashes = [dhash(Image.open(V1 / item["image"])) for item in v1_items]

    out: Path = args.out
    (out / "images").mkdir(parents=True, exist_ok=True)
    labels_path = out / "labels.json"
    labels = (json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists()
              else {"dataset_name": "Tunisia Visual Culture training drafts", "version": "2.0-draft",
                    "note": "Training only, never a test. Drafts until label_status is verifie.", "items": []})
    items: list[dict] = labels["items"]
    seen_pages = {item["source_page"] for item in items}
    kept_hashes = [int(item["dhash"], 16) for item in items if item.get("dhash")]

    def save() -> None:
        tmp = labels_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(labels_path)

    def take(client: httpx.Client, page: dict, query: str, found_for: str, visible: list[str],
             negative: list[str]) -> bool:
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        source_page = info.get("descriptionurl")
        licence = plain(meta.get("LicenseShortName", {}).get("value", ""))
        if (not source_page or source_page in seen_pages or source_page in test_pages
                or info.get("mime") not in ("image/jpeg", "image/png") or not licence_ok(licence, allowed)):
            return False
        try:
            url = info.get("thumburl") or info["url"]
            response = request_with_retry(lambda: client.get(url), max_retries=4, backoff_base_s=5.0)
            image = Image.open(io.BytesIO(response.content)).convert("RGB")
        except (ProviderError, httpx.HTTPError, OSError, KeyError):
            return False
        fingerprint = dhash(image)
        if any(hamming(fingerprint, other) <= NEAR_DUPLICATE_BITS for other in test_hashes + kept_hashes):
            seen_pages.add(source_page)
            return False
        index = sum(1 for item in items if item["found_for"] == found_for) + 1
        name = f"images/{found_for}_{index:03d}.jpg"
        image.thumbnail((640, 640))
        image.save(out / name, quality=90)
        items.append({
            "image": name, "source_title": page.get("title", "").removeprefix("File:"), "source_page": source_page,
            "license": licence, "author": plain(meta.get("Artist", {}).get("value", "")) or None,
            "query": query, "found_for": found_for, "visible_concepts": visible, "negative_concepts": negative,
            "fully_labelled": False, "label_status": "a_verifier", "group": source_page, "dhash": f"{fingerprint:016x}",
        })
        seen_pages.add(source_page)
        kept_hashes.append(fingerprint)
        save()
        time.sleep(0.2)  # polite to upload.wikimedia.org
        return True

    def fill(client: httpx.Client, found_for: str, queries: list[str], target: int, visible: list[str],
             negative: list[str]) -> int:
        count = sum(1 for item in items if item["found_for"] == found_for)
        offsets = dict.fromkeys(queries, 0)
        while count < target and offsets:
            for query in list(offsets):
                pages = search(client, query, 20, offsets[query])
                offsets[query] += 20
                if not pages or offsets[query] > 200:
                    offsets.pop(query)
                for page in pages:
                    if count >= target:
                        break
                    count += take(client, page, query, found_for, visible, negative)
                if count >= target:
                    break
        return count

    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for concept, queries in sources["concepts"].items():
            count = fill(client, concept, queries, args.per_concept, [concept], [])
            print(f"{concept:<30} {count}/{args.per_concept}", flush=True)
        for number, decoy in enumerate(sources["decoys"], 1):
            found_for = f"leurre_{number:02d}"
            count = fill(client, found_for, [decoy["query"]], args.decoys_per_query, [], decoy["negative_concepts"])
            print(f"{found_for} {decoy['query']:<27} {count}/{args.decoys_per_query}", flush=True)
    print(f"\n{len(items)} image(s) dans {labels_path}. Relisez-les : python scripts/review_concepts.py")


if __name__ == "__main__":
    main()
