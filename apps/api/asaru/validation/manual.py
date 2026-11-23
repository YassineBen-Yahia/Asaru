"""Sons ajoutés à la main : un point `son` que l'utilisateur crée lui-même, sans détection de l'IA.

Le point naît déjà placé (`approuve`, `nature: humain`, `source_module: manuel`) : le clic « Placer ce son »
est la décision. Les fonctions ici sont pures (elles modifient la liste de points en place) ; les routes
s'occupent des droits, du solde et de la sauvegarde.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from asaru.core.schemas import Decision, Point, PointType
from asaru.validation.links import LINK_MODULE, id_factory

MANUAL_MODULE = "manuel"
MIN_LENGTH_S = 0.1
MANUAL_LABEL = "Son ajouté par vous"


class ManualSoundError(ValueError):
    """The range or the point is not acceptable (the message is in French, ready for the API)."""


def check_interval(start: float, end: float, duration: float | None) -> None:
    """`0 <= start < end <= duration` and at least `MIN_LENGTH_S` long (no upper bound if the duration is unknown)."""
    if not (math.isfinite(start) and math.isfinite(end)):
        raise ManualSoundError("Indiquez le début et la fin du son, en secondes.")
    if start < 0:
        raise ManualSoundError("Le début du son ne peut pas être avant le début du film.")
    if end - start < MIN_LENGTH_S:
        raise ManualSoundError(f"Le son doit durer au moins {MIN_LENGTH_S} s : la fin doit suivre le début.")
    if duration is not None and end > duration:
        raise ManualSoundError(f"La fin du son dépasse la fin du film ({duration:.1f} s).")


def check_gain(gain_db: float) -> None:
    if not math.isfinite(gain_db) or not -60 <= gain_db <= 20:
        raise ManualSoundError("Le volume du son doit être compris entre -60 et 20 dB.")


def add_manual_sound(points: list[Point], project_id: str, sound_id: str, start: float, end: float,
                     gain_db: float, reserved: Iterable[str] = ()) -> tuple[Point, Decision]:
    """Creates the placed point, appends it to `points` and returns it with its decision."""
    point = Point(
        id=id_factory(points, reserved)(), project_id=project_id, type=PointType.son,
        start=round(start, 3), end=round(end, 3),
        risk="Son ajouté par vous, sans proposition de l'IA.",
        proposal={"query": "", "candidates": [], "chosen": sound_id, "gain_db": gain_db,
                  "label": MANUAL_LABEL, "sme_actif": True},
        nature="humain", status="approuve", source_module=MANUAL_MODULE,
    )
    points.append(point)
    return point, Decision(point_id=point.id, decision="approuve", mode="manuel")


MANUAL_NOTE_RISK = "Note ajoutée par vous, sans proposition de l'IA."


def add_manual_note(points: list[Point], project_id: str, term: str, note_short: str, note_long: str,
                    start: float, end: float, reserved: Iterable[str] = ()) -> tuple[Point, Decision]:
    """Creates a cultural note the user wrote, already placed (the « Ajouter la note » click is the decision),
    appends it to `points` and returns it with its decision. Not tied to a sound: it has a time of its own."""
    point = Point(
        id=id_factory(points, reserved)(), project_id=project_id, type=PointType.sens,
        start=round(start, 3), end=round(end, 3), risk=MANUAL_NOTE_RISK,
        proposal={"glossary_id": None, "term": term, "note_short": note_short,
                  "note_long": note_long or note_short, "in_glossary": False},
        nature="humain", status="approuve", source_module=MANUAL_MODULE,
    )
    points.append(point)
    return point, Decision(point_id=point.id, decision="approuve", mode="manuel")


def _manual_point(points: list[Point], point_id: str) -> Point:
    pt = next((p for p in points if p.id == point_id), None)
    if pt is None:
        raise KeyError("Élément introuvable : il a peut-être été supprimé.")
    if pt.source_module != MANUAL_MODULE:
        raise ManualSoundError("Seuls les sons et les notes ajoutés par vous peuvent être supprimés : "
                               "rejetez celui-ci à la place.")
    return pt


def move_point(points: list[Point], point_id: str, start: float, end: float,
               duration: float | None) -> list[Point]:
    """Changes when a sound or a cultural note plays: the AI's points as well as the user's (the user decides
    the timing). A note that came with a sound is simultaneous with it and only follows it. The first time an AI
    point moves, its original range is kept in `proposal.intervalle_ia` (the passport reads it).
    Returns the point and the notes that moved with it."""
    pt = next((p for p in points if p.id == point_id), None)
    if pt is None:
        raise KeyError("Élément introuvable : il a peut-être été supprimé.")
    if pt.type == PointType.sens and pt.source_module == LINK_MODULE:
        raise ManualSoundError("Cette note accompagne un son : déplacez le son.")
    check_interval(start, end, duration)
    start, end = round(start, 3), round(end, 3)
    if pt.source_module != MANUAL_MODULE and "intervalle_ia" not in pt.proposal and (start, end) != (pt.start, pt.end):
        pt.proposal["intervalle_ia"] = [pt.start, pt.end]
    moved = [pt, *(p for p in points if p.id in pt.linked_to)]
    for p in moved:
        p.start, p.end = start, end
    return moved


def was_moved(point: Point) -> bool:
    """Whether an AI point plays at another time than the one the AI proposed."""
    original = point.proposal.get("intervalle_ia")
    if not original:
        return False
    return (abs(point.start - original[0]) > 0.0005 or abs(point.end - original[1]) > 0.0005)


def remove_manual_sound(points: list[Point], point_id: str) -> list[str]:
    """Deletes a manual sound and the notes that came with it, in place. Returns every removed id.
    The ids stay reserved: the decision that created the sound remains in the log."""
    pt = _manual_point(points, point_id)
    gone = {pt.id, *pt.linked_to}
    removed = [p.id for p in points if p.id in gone]
    points[:] = [p for p in points if p.id not in gone]
    return removed
