#!/usr/bin/env python3
"""ASARU en ligne de commande.

  python scripts/run_pipeline.py samples/scene1.mp4 --modules subtitles,culture
  python scripts/run_pipeline.py --project <id> --approve-all
  python scripts/run_pipeline.py --project <id> --export
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings
from asaru.core.http import CloudNotAllowedError, ProviderError
from asaru.core.media import MediaError
from asaru.core.pipeline import SELECTABLE, DependencyError, run_pipeline
from asaru.core.storage import ProjectRepository
from asaru.export.kit import export_project, subtitle_streams
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library
from asaru.validation.links import apply_link_rules, approve_all, decide, set_sme


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="ASARU : points de passage d'un film.")
    ap.add_argument("video", nargs="?", help="vidéo à analyser (crée un projet)")
    ap.add_argument("--modules", default="subtitles,culture,foley",
                    help=f"modules à appliquer, séparés par des virgules ({', '.join(SELECTABLE)})")
    ap.add_argument("--project", help="identifiant du projet (nouveau ou existant)")
    ap.add_argument("--approve-all", action="store_true",
                    help="approuve tous les points (preuve uniquement) et applique les liens")
    ap.add_argument("--approve", help="ids à approuver, ex. pp_001,pp_004")
    ap.add_argument("--reject", help="ids à rejeter")
    ap.add_argument("--rewrite", help="id à réécrire (avec --proposal)")
    ap.add_argument("--proposal", help="JSON de la nouvelle proposition, ex. '{\"note_short\": \"…\"}'")
    ap.add_argument("--sme-off", help="ids de points son dont le SME est décoché (couche accessibilité)")
    ap.add_argument("--sme-on", help="ids de points son dont le SME est recoché")
    ap.add_argument("--list", action="store_true", help="affiche les points du projet")
    ap.add_argument("--export", action="store_true", help="exporte le kit")
    ap.add_argument("--fake", action="store_true", help="fournisseurs ASR/LLM simulés (hors ligne)")
    ap.add_argument("--config", help="chemin d'un settings.yaml alternatif")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap.parse_args(argv)


def show_points(points) -> None:
    for p in points:
        summary = {
            "sens": lambda q: f"{q['term']} : {q['note_short']}",
            "son": lambda q: f"{q.get('label', q['query'])} → {q['chosen']}"
                             + ("" if q.get("sme_actif", True) else "  (SME décoché)"),
        }[p.type.value](p.proposal)
        link = f"  ⇠ {','.join(p.linked_to)}" if p.linked_to else ""
        print(f"  {p.id}  {p.type.value:<4} {p.start:6.2f}–{p.end:6.2f} s  "
              f"{p.status.value:<9}  {summary}{link}")


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    settings = load_settings(args.config)
    if args.fake:
        settings.providers.asr = settings.providers.llm = "fake"
    repo = ProjectRepository(settings.resolve(settings.paths.storage))

    if args.video:
        selected = [m.strip() for m in args.modules.split(",") if m.strip()]
        project = run_pipeline(Path(args.video), selected, settings, repo, project_id=args.project)
        points = repo.load_points(project.id)
        print(f"\n{len(points)} point(s) de passage :")
        show_points(points)
        print(f"\nÉtape suivante : python scripts/run_pipeline.py --project {project.id} --approve-all")
        return 0

    if not args.project:
        print("Indiquez une vidéo ou --project <id>.", file=sys.stderr)
        return 2
    pid = args.project
    points = repo.load_points(pid)
    library = load_library(settings)
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary))}

    changed = False
    if args.approve_all:
        decisions, created = approve_all(points, library, glossary)
        repo.append_decisions(pid, decisions)
        print(f"{len(decisions)} point(s) approuvé(s) en bloc (preuve uniquement, pas une relecture).")
        for p in created:
            print(f"  + {p.id} ({p.type.value}) créé par règle de lien depuis {p.linked_to[0]}")
        changed = True
    manual = []
    for ids, kind in ((args.approve, "approuve"), (args.reject, "rejete")):
        for pid_ in (ids or "").split(","):
            if pid_.strip():
                manual.append(decide(points, pid_.strip(), kind))
    if args.rewrite:
        if not args.proposal:
            print("--rewrite demande --proposal '<json>'.", file=sys.stderr)
            return 2
        manual.append(decide(points, args.rewrite, "reecrit", json.loads(args.proposal)))
    if manual:
        repo.append_decisions(pid, manual)
        for p in apply_link_rules(points, library, glossary):
            print(f"  + {p.id} ({p.type.value}) créé par règle de lien depuis {p.linked_to[0]}")
        print(f"{len(manual)} décision(s) enregistrée(s).")
        changed = True
    for ids, active in ((args.sme_off, False), (args.sme_on, True)):
        for pid_ in (ids or "").split(","):
            if pid_.strip():
                set_sme(points, pid_.strip(), active)
                print(f"SME {'coché' if active else 'décoché'} pour {pid_.strip()}.")
                changed = True
    if changed:
        repo.save_points(pid, points)
        project = repo.load_project(pid)
        project.status = "valide"
        repo.save_project(project)

    if args.list or (changed and not args.export):
        show_points(points)

    if args.export:
        info = export_project(pid, settings, repo)
        out = repo.paths(pid).export
        print(f"Kit exporté dans {out}")
        print(f"  audio : {info['audio']}")
        for f in info["fichiers"]:
            print(f"  - {f}")
        for s in subtitle_streams(out / info["video"]):
            print(f"  piste {s['codec']} « {s['title']} » ({s['language']})")
        for w in info["avertissements"]:
            print(f"  ⚠ {w}")
        print(f"  durée de l'export : {info['duree_s']:.2f} s")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (DependencyError, CloudNotAllowedError, ProviderError, MediaError,
            FileNotFoundError, FileExistsError, KeyError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        sys.exit(1)
