#!/usr/bin/env python3
"""Télécharge des sons CC0 depuis Freesound pour les entrées EN ATTENTE de data/library/records.yaml.

  python scripts/fetch_freesound.py            # nécessite FREESOUND_API_KEY dans .env
  python scripts/fetch_freesound.py --dry-run  # affiche les candidats sans télécharger

Règles : licence CC0 uniquement ; enregistrements réels ; auteur, licence et URL source notés.
Les aperçus Freesound (HQ) sont utilisés : l'original complet demande une authentification OAuth2.
Vérifiez ensuite chaque son à l'écoute (lieu réel, voix identifiables) avant de l'utiliser.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings  # noqa: E402
from asaru.core.http import request_with_retry  # noqa: E402

API = "https://freesound.org/apiv2/search/text/"
QUERIES = {
    "souk_ambiance": ["souk tunis", "medina market ambience", "souk ambience"],
    "pas_pierre": ["footsteps stone", "footsteps cobblestone"],
    "youyous": ["zaghareet", "ululation", "youyou"],
    "ambiance_marche_cc0": ["market crowd"],
    "rue_urbaine_cc0": ["busy street ambience"],
    "pas_sol_pierre_cc0": ["footsteps stone"],
    "porte_bois_cc0": ["wooden door close"],
    "vaisselle_ceramique_cc0": ["ceramic dishes"],
    "the_verse_cc0": ["tea pouring"],
    "cour_ecole_vide_cc0": ["school yard ambience"],
    "oiseaux_matin_cc0": ["morning birds"],
}
HEADER = """# Bibliothèque de sons ASARU : enregistrements RÉELS uniquement (CC0 Freesound ou enregistrements
# de l'équipe). Aucun son synthétique ne doit être présenté comme réel.
# Les entrées complétées par scripts/fetch_freesound.py doivent être vérifiées à l'écoute
# (lieu réel, voix identifiables) par l'ingénieur·e son.

"""


def is_cc0(license_url: str) -> bool:
    return "publicdomain/zero" in license_url


def search(client: httpx.Client, key: str, query: str) -> list[dict]:
    params = {"query": query, "filter": 'license:"Creative Commons 0" duration:[3 TO 120]',
              "fields": "id,name,username,license,url,previews,geotag,duration,tags",
              "sort": "rating_desc", "page_size": 5, "token": key}
    return request_with_retry(lambda: client.get(API, params=params)).json().get("results", [])


def preview_url(sound: dict) -> str:
    """Return the directly playable Freesound preview used by this prototype library."""
    return sound["previews"]["preview-hq-mp3"]


def needs_acquisition(record: dict, sounds_dir: Path) -> bool:
    """A curated record needs retrieval until both its file and source attribution exist."""
    return record["id"] in QUERIES and (not (sounds_dir / record["fichier"]).exists() or not record.get("source_url"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    settings = load_settings()
    key = os.environ.get("FREESOUND_API_KEY", "").strip()
    records_path = settings.resolve(settings.paths.library)
    sounds_dir = settings.resolve(settings.paths.library_sounds)
    records = yaml.safe_load(records_path.read_text(encoding="utf-8"))
    missing = [r for r in records if needs_acquisition(r, sounds_dir)]

    if not key:
        print("FREESOUND_API_KEY absente : rien n'est téléchargé.")
        print("Ajoutez la clé dans .env, ou déposez vos propres enregistrements dans "
              f"{sounds_dir} :")
        for r in missing:
            print(f"  - {r['fichier']}  ({r['id']}, SME : {r.get('sme_fr')})")
        return 1

    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for rec in missing:
            chosen = None
            for q in QUERIES.get(rec["id"], [rec["id"]]):
                results = [s for s in search(client, key, q) if is_cc0(s["license"])]
                if results:
                    chosen = results[0]
                    break
            if chosen is None:
                print(f"✗ {rec['id']} : aucun son CC0 trouvé.")
                continue
            print(f"✓ {rec['id']} : « {chosen['name']} » par {chosen['username']} ({chosen['url']})")
            if args.dry_run:
                continue
            sound_path = sounds_dir / rec["fichier"]
            if not sound_path.exists():
                preview = preview_url(chosen)
                sound_path.write_bytes(request_with_retry(lambda u=preview: client.get(u)).content)
            rec.update({
                "titre": chosen["name"],
                "auteur": chosen["username"],
                "licence": "CC0 1.0",
                "source_url": chosen["url"],
                "lieu": chosen.get("geotag") or None,
                "nature": "reel",
            })
            if rec["lieu"] is None:
                print("    ⚠ lieu inconnu : vérifier qu'il s'agit bien d'un enregistrement tunisien.")

    if not args.dry_run:
        records_path.write_text(HEADER + yaml.safe_dump(records, allow_unicode=True, sort_keys=False),
                                encoding="utf-8")
        print(f"{records_path} mis à jour.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
