"""Write the API's OpenAPI schema to apps/web/lib/openapi.json, the source of apps/web/lib/api-schema.ts.

Run from apps/api after changing a route or an API model, then `pnpm gen:api` in apps/web:

    .venv/Scripts/python scripts/export_openapi.py      (Windows; .venv/bin/python elsewhere)

`tests/test_openapi_contract.py` fails while the committed file differs from the code.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
TARGET = API_ROOT.parent / "web" / "lib" / "openapi.json"


def openapi_text() -> str:
    """The schema as committed: sorted keys, two-space indent, final newline (stable diffs)."""
    from asaru.api.app import create_app
    from asaru.core.config import load_settings

    settings = load_settings()
    # create_app opens the database: point every writable path at a throwaway folder.
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        settings.paths.storage = tmp_path / "storage"
        settings.paths.database = tmp_path / "asaru.db"
        settings.paths.library_uploads = tmp_path / "library"
        schema = create_app(settings).openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    sys.path.insert(0, str(API_ROOT))
    TARGET.write_text(openapi_text(), encoding="utf-8", newline="\n")
    print(f"Schéma OpenAPI écrit dans {TARGET}")


if __name__ == "__main__":
    main()
