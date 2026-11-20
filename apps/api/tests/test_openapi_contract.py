"""The web client's copy of the API schema (apps/web/lib/openapi.json) must match the code.

When this fails: run `python scripts/export_openapi.py` here, then `pnpm gen:api` in apps/web; `pnpm typecheck`
then names every hand-written type in apps/web/lib/api.ts that no longer has the API model's fields.
"""

import importlib.util
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = API_ROOT / "scripts" / "export_openapi.py"


def _export_module():
    spec = importlib.util.spec_from_file_location("export_openapi", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_openapi_matches_the_code():
    module = _export_module()
    committed = module.TARGET.read_text(encoding="utf-8")
    assert committed == module.openapi_text(), (
        "apps/web/lib/openapi.json est périmé : lancez `python scripts/export_openapi.py` (apps/api), "
        "puis `pnpm gen:api` (apps/web)."
    )
