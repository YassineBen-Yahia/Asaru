"""Import a supplied curated Tunisian expression dataset into the ASARU YAML glossary."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml


def slugify(value: str) -> str:
    return "".join(char if char.isalnum() else "_" for char in value.lower()).strip("_")


def short_note(value: str) -> str:
    value = " ".join(value.split())
    return value if len(value) <= 80 else value[:79].rsplit(" ", 1)[0] + "…"


def import_entries(current: list[dict], dataset: dict) -> list[dict]:
    """Merge importable curated entries, retaining existing project entries."""
    source_urls = {source["id"]: source.get("url", "") for source in dataset["metadata"]["sources"]}
    existing = {entry["id"] for entry in current}
    result = list(current)
    for entry in dataset["entries"]:
        cited = [source_urls[source] for source in entry.get("sources", [])
                 if source != "scribd_799594827" and source_urls.get(source)]
        if not cited:
            continue
        identifier = f"{entry['id'].lower()}_{slugify(entry['transcription'])}"
        if identifier in existing:
            continue
        result.append({
            "id": identifier,
            "formes": [entry["transcription"], entry["arabe"]],
            "type": entry["type"],
            "note_courte": short_note(entry["traduction_equivalente"]),
            "note_longue": " ".join((entry["explication"] + " " + entry["reference_culturelle"]).split()),
            "valide_par": None,
            "statut": "brouillon",
            "source": "Base curatée fournie : " + ", ".join(cited),
        })
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("glossary", type=Path)
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    current = yaml.safe_load(args.glossary.read_text(encoding="utf-8")) or []
    entries = import_entries(current, dataset)
    header = (
        "# Glossaire culturel tunisien — BROUILLON.\n"
        "# Les entrées importées restent à valider par un membre tunisien.\n"
        "# Le fichier Scribd de contrôle n’est jamais importé comme contenu source.\n\n"
    )
    args.glossary.write_text(header + yaml.safe_dump(entries, allow_unicode=True, sort_keys=False, width=120),
                             encoding="utf-8")
    print(f"{len(entries)} entrées dans {args.glossary}")


if __name__ == "__main__":
    main()
