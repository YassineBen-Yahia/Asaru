#!/usr/bin/env python3
"""Mesure une analyse complète avec 1, 2, 3… machines et compare les passages (docs/calcul-reparti.md).

  python scripts/bench_distributed.py film.mp4 --ollama gemma4:12b --machines 1 --label "1 PC"
  python scripts/bench_distributed.py film.mp4 --ollama gemma4:12b --machines 3 --label "3 PC"
  python scripts/bench_distributed.py film.mp4 --ollama gemma4:12b --machines 3 --lots-sous-titres 3 --label "lots de 3"
  python scripts/bench_distributed.py film.mp4 --tableau          # seulement le tableau des passages déjà faits

Les machines sont celles de ASARU_OLLAMA_URLS (apps/api/.env) ou de settings.yaml ; `--machines N` garde les N
premières. Chaque passage tourne dans un dossier à part (storage/bench/), sans toucher aux comptes, aux projets ni
aux crédits, avec un cache neuf : le LLM et la vision sont vraiment appelés. Seule la transcription est reprise du
passage précédent (elle ne dépend pas des machines ; `--asr-neuf` pour la refaire). Les résultats s'ajoutent à
storage/bench/resultats.jsonl et le tableau compare tous les passages faits sur la même vidéo.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from asaru.core import workers  # noqa: E402
from asaru.core.cache import file_sha256  # noqa: E402
from asaru.core.config import load_settings  # noqa: E402
from asaru.core.pipeline import SELECTABLE, analyse_project, create_project  # noqa: E402
from asaru.core.storage import open_repository  # noqa: E402
from asaru.core.worker_check import chat_once, machines_in_use, use_ollama  # noqa: E402

BENCH = Path(__file__).resolve().parents[1] / "storage" / "bench"
RESULTS = BENCH / "resultats.jsonl"
ASR_CACHE = BENCH / "cache_transcription"
ORDER = ["prepare", "transcription", "subtitles", "sound_analysis", "culture", "foley"]


def keep_first(settings, n: int) -> None:
    """`--machines N`: the first N machines of every role."""
    roles = [lst for per_role in settings.distributed.workers.values() for lst in per_role.values() if lst]
    if not roles:
        raise SystemExit("--machines demande des machines configurées (ASARU_OLLAMA_URLS dans apps/api/.env, "
                         "ou distributed.workers dans settings.yaml).")
    if n > max(len(lst) for lst in roles):
        raise SystemExit(f"--machines {n} : seulement {max(len(lst) for lst in roles)} machine(s) configurée(s).")
    for per_role in settings.distributed.workers.values():
        for role, lst in per_role.items():
            per_role[role] = lst[:n]


def warm_up(settings) -> None:
    """Load the model on every machine first, so the measure does not count a model loading."""
    machines = [m for m in machines_in_use(settings) if m["provider"] == "ollama"]
    timeout = httpx.Timeout(settings.http.timeout_s, connect=settings.http.connect_timeout_s)

    def one(machine):
        out = []
        for model in dict.fromkeys(machine["roles"].values()):
            try:
                out.append(f"{model} prêt en {chat_once(machine['url'], model, timeout)} s")
            except httpx.HTTPError as exc:
                out.append(f"{model} : ÉCHEC ({type(exc).__name__} : {exc})")
        return machine["label"], out

    if not machines:
        return
    print("Chauffe (chargement du modèle sur chaque machine, non compté) :")
    with ThreadPoolExecutor(max_workers=len(machines)) as pool:
        for label, lines in pool.map(one, machines):
            print(f"   [{label}] " + " · ".join(lines))
    print()


def run(args) -> dict:
    settings = load_settings()
    if args.ollama is not None:
        use_ollama(settings, args.ollama or None)
    if args.machines:
        keep_first(settings, args.machines)
    if args.lots_images is not None:
        settings.distributed.vision_batch_size = args.lots_images
    if args.lots_sous_titres is not None:
        settings.subtitles.batch_size = args.lots_sous_titres
    if settings.fake_mode:
        print("ATTENTION : mode simulé (ASARU_FAKE=1) : aucun modèle n'est appelé, les temps ne veulent rien dire.\n")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = BENCH / "passages" / stamp
    settings.paths.storage = run_dir / "projets"
    settings.paths.database = run_dir / "asaru.db"
    settings.paths.library_uploads = run_dir / "bibliotheque"
    repo = open_repository(settings)

    machines = {role: [m.label for m in settings.workers(getattr(settings.providers, role), role)] or ["une seule"]
                for role in ("llm", "vision")}
    print(f"llm : {settings.providers.llm} ({settings.models.get(settings.providers.llm, {}).get('llm', '?')}) "
          f"· vision : {settings.providers.vision} · images par requête : {settings.distributed.vision_batch_size}"
          f" · répliques par lot de sous-titres : {settings.subtitles.batch_size}")
    for role, labels in machines.items():
        print(f"   machines {role} : {', '.join(labels)}")
    print()
    if not args.sans_chauffe:
        warm_up(settings)

    video = Path(args.video).resolve()
    project = create_project(video, args.modules, settings, repo, project_id="bench", title=video.stem)
    paths = repo.paths("bench")
    seeded: set[str] = set()
    if not args.asr_neuf and ASR_CACHE.exists():
        (paths.cache / "asr").mkdir(parents=True, exist_ok=True)
        for f in ASR_CACHE.glob("*.json"):
            shutil.copy2(f, paths.cache / "asr" / f.name)
            seeded.add(f.name)

    before = workers.POOL.snapshot()
    t0 = time.perf_counter()
    error = ""
    try:
        project = analyse_project("bench", settings, repo, echo=print)
    except Exception as exc:  # the failure is in the project's jobs; the measure is still recorded
        error = f"{type(exc).__name__} : {exc}"
        project = repo.load_project("bench")
    wall = round(time.perf_counter() - t0, 1)
    after = workers.POOL.snapshot()

    # The cache answered when the transcription ran without writing a new entry (the real ASR writes one).
    asr_cache = paths.cache / "asr"
    written = {f.name for f in asr_cache.glob("*.json")} - seeded if asr_cache.exists() else set()
    transcribed = any(j.module == "transcription" and j.status == "termine" for j in project.jobs)
    reused = bool(seeded) and transcribed and not written and not settings.fake_mode
    if (paths.cache / "asr").exists():  # keep the transcription for the next runs
        ASR_CACHE.mkdir(parents=True, exist_ok=True)
        for f in (paths.cache / "asr").glob("*.json"):
            shutil.copy2(f, ASR_CACHE / f.name)
    for heavy in (paths.video, paths.audio):  # the JSON results stay, to compare their quality
        heavy.unlink(missing_ok=True)
    shutil.rmtree(paths.work, ignore_errors=True)

    per_machine = {}
    for url, stats in after.items():
        old = before.get(url, {"appels": 0, "echecs": 0, "secondes": 0.0})
        calls = stats["appels"] - old["appels"]
        if calls:
            per_machine[stats["machine"]] = {"appels": calls, "echecs": stats["echecs"] - old["echecs"],
                                             "secondes_occupee": round(stats["secondes"] - old["secondes"], 1)}
    return {
        "date": datetime.now().isoformat(timespec="seconds"),
        "label": args.label or f"{len(machines['llm'])} machine(s)",
        "video": video.name,
        "video_sha256": file_sha256(video)[:16],
        "duree_film_s": round(project.duration_s or 0, 1),
        "llm": f"{settings.providers.llm}:{settings.models.get(settings.providers.llm, {}).get('llm', '')}",
        "vision": f"{settings.providers.vision}:{settings.models.get(settings.providers.vision, {}).get('vision', '')}",
        "machines": machines,
        "images_par_requete": settings.distributed.vision_batch_size,
        "repliques_par_lot": settings.subtitles.batch_size,
        "transcription_reprise": reused,
        "modules": {j.module: j.duration_s for j in project.jobs},
        "statuts": {j.module: j.status for j in project.jobs},
        "total_s": wall,
        "par_machine": per_machine,
        "erreur": error,
        "dossier": str(run_dir),
    }


def table(video_sha: str) -> None:
    rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if r["video_sha256"] == video_sha]
    if not rows:
        print("Aucun passage enregistré pour cette vidéo.")
        return
    names = {"prepare": "prép.", "transcription": "transcr.", "subtitles": "sous-titres",
             "sound_analysis": "images+son", "culture": "culture", "foley": "foley"}
    cols = [m for m in ORDER if any(m in r["modules"] for r in rows)]
    head = ["passage", "machines"] + [names[m] for m in cols] + ["total", "hors transcr.", "× durée du film"]
    lines = []
    for r in rows:
        cells = [r["label"], str(len(r["machines"]["llm"]) if r["machines"]["llm"] != ["une seule"] else 1)]
        for m in cols:
            d = r["modules"].get(m)
            mark = "*" if m == "transcription" and r.get("transcription_reprise") else ""
            mark += " ÉCHEC" if r["statuts"].get(m) == "echec" else ""
            cells.append("-" if d is None else f"{d:.0f} s{mark}")
        cells.append(f"{r['total_s']:.0f} s")
        # What the machines change: the analysis without the transcription (reused from one run to the next).
        cells.append(f"{r['total_s'] - (r['modules'].get('transcription') or 0):.0f} s")
        film = r["duree_film_s"] or 0
        cells.append(f"{r['total_s'] / film:.1f}" if film else "-")
        lines.append(cells)
    widths = [max(len(str(x)) for x in col) for col in zip(head, *lines, strict=True)]
    print(f"\nPassages sur « {rows[-1]['video']} » ({rows[-1]['duree_film_s']} s de film) :")
    print("  ".join(h.ljust(w) for h, w in zip(head, widths, strict=True)))
    for cells in lines:
        print("  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True)))
    if any(r.get("transcription_reprise") for r in rows):
        print("* transcription reprise du passage précédent (elle ne dépend pas des machines).")
    print("Comparer la colonne « hors transcr. » : c'est la part que les machines changent.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", help="la vidéo à analyser (la même pour tous les passages à comparer)")
    parser.add_argument("--machines", type=int, help="garder seulement les N premières machines")
    parser.add_argument("--label", default="", help="nom du passage dans le tableau, ex. « 3 PC »")
    parser.add_argument("--ollama", nargs="?", const="", metavar="MODELE",
                        help="faire passer llm et vision par Ollama (avec ce modèle, sinon celui de settings.yaml)")
    parser.add_argument("--modules", nargs="+", default=list(SELECTABLE), choices=SELECTABLE,
                        help="analyses à lancer (par défaut : toutes)")
    parser.add_argument("--lots-images", type=int, metavar="N",
                        help="images par requête de vision pour ce passage (0 = toutes ; défaut : settings.yaml)")
    parser.add_argument("--lots-sous-titres", type=int, metavar="N",
                        help="répliques par lot de sous-titres pour ce passage (défaut : settings.yaml, 40)")
    parser.add_argument("--asr-neuf", action="store_true", help="refaire la transcription au lieu de la reprendre")
    parser.add_argument("--sans-chauffe", action="store_true", help="ne pas charger le modèle avant de mesurer")
    parser.add_argument("--tableau", action="store_true", help="afficher seulement le tableau des passages")
    args = parser.parse_args()

    video = Path(args.video)
    if not video.exists():
        print(f"Vidéo introuvable : {video}")
        return 1
    if args.tableau:
        if RESULTS.exists():
            table(file_sha256(video)[:16])
        return 0

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request already comes from the pool
    result = run(args)
    BENCH.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")

    print(f"\nTotal : {result['total_s']} s pour {result['duree_film_s']} s de film.")
    for name, stats in result["par_machine"].items():
        print(f"   [{name}] {stats['appels']} appel(s), occupée {stats['secondes_occupee']} s"
              + (f", {stats['echecs']} échec(s)" if stats["echecs"] else ""))
    if result["erreur"]:
        print(f"ÉCHEC de l'analyse : {result['erreur']}")
    print(f"Résultats (sous-titres, notes, descriptions d'images) : {result['dossier']}")
    table(result["video_sha256"])
    return 1 if result["erreur"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
