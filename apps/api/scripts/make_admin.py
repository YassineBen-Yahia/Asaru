#!/usr/bin/env python3
"""Donne (ou retire) le droit d'administration du registre à un compte existant.

  python scripts/make_admin.py amel@exemple.tn            # ce compte peut traiter les signalements
  python scripts/make_admin.py amel@exemple.tn --retirer  # il ne le peut plus

Un·e administrateur·rice confirme ou classe les signalements du registre public (page /admin/signalements).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings  # noqa: E402
from asaru.core.db import database_for  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email", help="e-mail du compte")
    parser.add_argument("--retirer", action="store_true", help="retire le droit d'administration")
    args = parser.parse_args()
    with database_for(load_settings()).connect() as con:
        cur = con.execute("UPDATE accounts SET is_admin = ? WHERE email = ?",
                          (0 if args.retirer else 1, args.email.strip().lower()))
    if cur.rowcount == 0:
        print(f"Aucun compte avec l'e-mail {args.email}.", file=sys.stderr)
        return 1
    print(f"{args.email} {'n’est plus' if args.retirer else 'est maintenant'} administrateur·rice du registre.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
