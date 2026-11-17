"""Décisions de validation et règles de liaison entre points.

Un point `son` approuvé ou réécrit crée un point `sens` lié si le son choisi
référence le glossaire. Son SME n'est pas un point : il vient de la fiche du son
et rejoint la couche accessibilité à l'export (voir `set_sme`). Les règles sont
idempotentes et ne s'appliquent jamais aux points rejetés.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from asaru.core.schemas import (
    Decision,
    GlossaryEntry,
    LibrarySound,
    Point,
    PointType,
    Status,
    validate_proposal,
)

LINK_MODULE = "regle_de_lien"
DecisionKind = Literal["approuve", "reecrit", "rejete"]


def id_factory(points: list[Point]) -> Callable[[], str]:
    n = max((int(p.id.split("_")[1]) for p in points), default=0)

    def next_id() -> str:
        nonlocal n
        n += 1
        return f"pp_{n:03d}"

    return next_id


def decide(points: list[Point], point_id: str, decision: DecisionKind,
           new_proposal: dict | None = None, mode: str = "manuel") -> Decision:
    """Applique une décision et conserve la proposition initiale lors d'une réécriture."""
    pt = next((p for p in points if p.id == point_id), None)
    if pt is None:
        raise KeyError(f"Point introuvable : {point_id}")
    if decision == "reecrit":
        if not new_proposal:
            raise ValueError("Une réécriture demande une nouvelle proposition.")
        merged = {**pt.proposal, **new_proposal, "proposition_ia": pt.proposal}
        validate_proposal(pt.type, merged)
        pt.proposal, pt.nature, pt.status = merged, "humain", Status.reecrit
    elif decision == "approuve":
        pt.status = Status.approuve
    else:
        pt.status = Status.rejete
    return Decision(point_id=pt.id, decision=decision, mode=mode)


def set_sme(points: list[Point], point_id: str, active: bool) -> Point:
    """Coche ou décoche le SME d'un son placé (couche accessibilité). Ce n'est pas une décision
    sur le point : son statut ne change pas."""
    pt = next((p for p in points if p.id == point_id), None)
    if pt is None:
        raise KeyError(f"Point introuvable : {point_id}")
    if pt.type != PointType.son:
        raise ValueError(f"{point_id} n'est pas un point son : il n'a pas de SME.")
    pt.proposal["sme_actif"] = active
    return pt


def _has_link(points: list[Point], son_id: str, kind: PointType) -> bool:
    return any(p.type == kind and p.source_module == LINK_MODULE and son_id in p.linked_to
               for p in points)


def apply_link_rules(points: list[Point], library: dict[str, LibrarySound],
                     glossary: dict[str, GlossaryEntry]) -> list[Point]:
    """Append linked points to `points` (in place) and return the newly created ones."""
    next_id = id_factory(points)
    created: list[Point] = []
    for son in [p for p in points if p.type == PointType.son]:
        if son.status not in (Status.approuve, Status.reecrit):
            continue
        record = library.get(son.proposal.get("chosen") or "")
        if record is None:
            continue

        entry = glossary.get(record.glossary_ref or "")
        if entry is not None and not _has_link(points, son.id, PointType.sens):
            sens = Point(
                id=next_id(), project_id=son.project_id, type=PointType.sens,
                start=son.start, end=son.end,
                risk=f"Le son ajouté ({record.titre}) porte une référence culturelle à expliquer.",
                proposal={"glossary_id": entry.id, "term": entry.formes[0],
                          "note_short": entry.note_courte, "note_long": entry.note_longue,
                          "in_glossary": True, "note_source": "glossaire",
                          "glossary_statut": entry.statut},
                # Proposition créée par une règle : elle reste à valider.
                nature="ia", linked_to=[son.id], source_module=LINK_MODULE,
            )
            points.append(sens)
            created.append(sens)
            son.linked_to.append(sens.id)
    return created


def approve_all(points: list[Point], library: dict[str, LibrarySound],
                glossary: dict[str, GlossaryEntry]) -> tuple[list[Decision], list[Point]]:
    """Approuve les points en attente et ceux créés par les règles de liaison."""
    decisions: list[Decision] = []
    created_all: list[Point] = []
    while True:
        for p in points:
            if p.status == Status.a_valider:
                decisions.append(decide(points, p.id, "approuve", mode="approve_all"))
        created = apply_link_rules(points, library, glossary)
        if not created:
            return decisions, created_all
        created_all += created
