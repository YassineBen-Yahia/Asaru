"""Sons ajoutés à la main : un point `son` que l'utilisateur crée lui-même, sans détection de l'IA.

Le point naît déjà placé (`approuve`, `nature: humain`, `source_module: manuel`) : le clic « Placer ce son »
est la décision. Les fonctions ici sont pures (elles modifient la liste de points en place) ; les routes
s'occupent des droits, du solde et de la sauvegarde.
"""

from __future__ import annotations

from collections.abc import Iterable

from asaru.core.schemas import Decision, Point, PointType
from asaru.validation.links import id_factory

MANUAL_MODULE = "manuel"
MIN_LENGTH_S = 0.1
MANUAL_LABEL = "Son ajouté par vous"


class ManualSoundError(ValueError):
    """The range or the point is not acceptable (the message is in French, ready for the API)."""


def check_interval(start: float, end: float, duration: float | None) -> None:
    """`0 <= start < end <= duration` and at least `MIN_LENGTH_S` long (no upper bound if the duration is unknown)."""
    if start < 0:
        raise ManualSoundError("Le début du son ne peut pas être avant le début du film.")
    if end - start < MIN_LENGTH_S:
        raise ManualSoundError(f"Le son doit durer au moins {MIN_LENGTH_S} s : la fin doit suivre le début.")
    if duration is not None and end > duration:
        raise ManualSoundError(f"La fin du son dépasse la fin du film ({duration:.1f} s).")


def add_manual_sound(points: list[Point], project_id: str, sound_id: str, start: float, end: float,
                     gain_db: float, reserved: Iterable[str] = ()) -> tuple[Point, Decision]:
    """Creates the placed point, appends it to `points` and returns it with its decision."""
    point = Point(
        id=id_factory(points, reserved)(), project_id=project_id, type=PointType.son,
        start=round(start, 3), end=round(end, 3),
        risk="Son ajouté par vous : l'IA ne l'avait pas détecté.",
        proposal={"query": "", "candidates": [], "chosen": sound_id, "gain_db": gain_db,
                  "label": MANUAL_LABEL, "sme_actif": True},
        nature="humain", status="approuve", source_module=MANUAL_MODULE,
    )
    points.append(point)
    return point, Decision(point_id=point.id, decision="approuve", mode="manuel")
