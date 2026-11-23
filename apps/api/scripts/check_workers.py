#!/usr/bin/env python3
"""Vérifie que chaque machine du calcul réparti est prête (docs/calcul-reparti.md).

  python scripts/check_workers.py                       # machines de ASARU_OLLAMA_URLS (.env) ou de settings.yaml
  python scripts/check_workers.py --ollama gemma4:12b   # comme si llm et vision passaient par Ollama avec ce modèle
  python scripts/check_workers.py --rapide              # sans l'appel d'essai (joignable + modèle présent)

Pour chaque machine : joignable, version d'Ollama, modèle présent, temps d'une petite réponse (le premier appel
charge le modèle, le second est « à chaud ») et part du modèle sur la carte graphique (le reste tourne sur le
processeur, beaucoup plus lent). Code de sortie 1 si une machine n'est pas prête.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings  # noqa: E402
from asaru.core.worker_check import machines_in_use, probe_ollama, use_ollama  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ollama", nargs="?", const="", metavar="MODELE",
                        help="faire passer llm et vision par Ollama (avec ce modèle, sinon celui de settings.yaml)")
    parser.add_argument("--rapide", action="store_true", help="sans appel d'essai au modèle")
    args = parser.parse_args()

    settings = load_settings()
    if args.ollama is not None:
        use_ollama(settings, args.ollama or None)
    machines = machines_in_use(settings)
    if not machines:
        print("Aucune machine à vérifier : llm et vision ne passent par aucun serveur (mode simulé ?).")
        return 0
    print(f"llm : {settings.providers.llm} · vision : {settings.providers.vision} · "
          f"{len(machines)} machine(s), dans l'ordre de préférence\n")

    def check(machine: dict) -> dict:
        if machine["provider"] != "ollama":
            return {"joignable": None, "problemes": [], "avertissements": [], "modeles": {}, "version": ""}
        return probe_ollama(machine["url"], list(machine["roles"].values()), settings, generate=not args.rapide)

    with ThreadPoolExecutor(max_workers=len(machines)) as pool:
        reports = list(pool.map(check, machines))

    ready = True
    for machine, report in zip(machines, reports, strict=True):
        roles = ", ".join(f"{role} = {model}" for role, model in machine["roles"].items())
        print(f"[{machine['label']}]  {machine['url']}  ({roles})")
        if report["joignable"] is None:
            print(f"   fournisseur {machine['provider']} : non vérifié ici (seules les machines Ollama le sont)")
        elif report["joignable"]:
            print(f"   joignable, Ollama {report['version'] or '?'}")
        for model, info in report["modeles"].items():
            parts = ["présent" if info["present"] else "ABSENT"]
            if "premier_appel_s" in info:
                parts.append(f"1er appel {info['premier_appel_s']} s, à chaud {info['appel_chaud_s']} s")
            if "sur_la_carte_pct" in info:
                parts.append(f"{info['sur_la_carte_pct']} % sur la carte graphique")
            print(f"   {model} : " + " · ".join(parts))
        for problem in report["problemes"]:
            print(f"   PROBLÈME : {problem}")
        for warning in report["avertissements"]:
            print(f"   attention : {warning}")
        ready = ready and not report["problemes"]
        print()
    print("Toutes les machines sont prêtes." if ready else "Au moins une machine n'est pas prête (voir plus haut).")
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
