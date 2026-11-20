"""The API table of the root README lists exactly the routes the app serves.

Parameter names are ignored (`{id}` in the README stands for `{project_id}`, `{sound_id}`…), so is a query
string (`/api/registre?q=&page=`). A route added or removed without updating the README fails here.
"""

import re
from pathlib import Path

from asaru.api.app import create_app

README = Path(__file__).resolve().parents[3] / "README.md"
PARAM = re.compile(r"\{[^}]*\}")


def _normalize(path: str) -> str:
    return PARAM.sub("{}", path.split("?", 1)[0])


def _readme_paths() -> set[str]:
    text = README.read_text(encoding="utf-8")
    table = text.split("| Méthode | Route | Rôle |", 1)[1].split("\n\n", 1)[0]
    return {_normalize(p) for p in re.findall(r"`(/api/[^`]*)`", table)}


def _app_paths(settings) -> set[str]:
    # The OpenAPI paths are the served routes, whatever the router nesting.
    return {_normalize(p) for p in create_app(settings).openapi()["paths"]}


def test_readme_lists_every_route(settings):
    missing = _app_paths(settings) - _readme_paths()
    assert not missing, f"Routes absentes du tableau de l'API du README : {sorted(missing)}"


def test_readme_lists_no_route_that_does_not_exist(settings):
    unknown = _readme_paths() - _app_paths(settings)
    assert not unknown, f"Routes du README qui n'existent pas : {sorted(unknown)}"
