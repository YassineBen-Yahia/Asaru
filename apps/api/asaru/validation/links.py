"""Décisions de validation et liaison entre points.

Approuver un son ne crée jamais de point `sens` tout seul. Si le son choisi référence le
glossaire, l'utilisateur peut demander une note culturelle liée (`add_cultural_note`). Le SME
du son n'est pas un point : il vient de la fiche du son et rejoint la couche accessibilité à
l'export (voir `set_sme`).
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


def add_cultural_note(points: list[Point], point_id: str, library: dict[str, LibrarySound],
                      glossary: dict[str, GlossaryEntry]) -> Point:
    """Crée, à la demande de l'utilisateur, un point `sens` lié à un son placé.

    Rien n'est créé à l'approbation d'un son : un son peut n'avoir aucune portée culturelle, ou
    en avoir une qui ne demande pas de note. La note est une proposition (`a_valider`) tirée du
    glossaire ; elle n'est possible que si la fiche du son référence une entrée du glossaire.
    Idempotent : si la note existe déjà, elle est renvoyée telle quelle.
    """
    son = next((p for p in points if p.id == point_id), None)
    if son is None:
        raise KeyError(f"Point introuvable : {point_id}")
    if son.type != PointType.son:
        raise ValueError(f"{point_id} n'est pas un point son : on ne lui ajoute pas de note culturelle.")
    if son.status not in (Status.approuve, Status.reecrit):
        raise ValueError("Placez d'abord le son avant d'ajouter une note culturelle.")
    record = library.get(son.proposal.get("chosen") or "")
    entry = glossary.get(record.glossary_ref or "") if record else None
    if record is None or entry is None:
        raise ValueError("Ce son n'est lié à aucune entrée du dictionnaire culturel.")

    existing = next((p for p in points if p.type == PointType.sens and p.source_module == LINK_MODULE
                     and son.id in p.linked_to), None)
    if existing is not None:
        return existing

    sens = Point(
        id=id_factory(points)(), project_id=son.project_id, type=PointType.sens,
        start=son.start, end=son.end,
        risk=f"Le son ajouté ({record.titre}) porte une référence culturelle à expliquer.",
        proposal={"glossary_id": entry.id, "term": entry.formes[0],
                  "note_short": entry.note_courte, "note_long": entry.note_longue,
                  "in_glossary": True, "note_source": "glossaire",
                  "glossary_statut": entry.statut},
        # Demandée par l'utilisateur mais rédigée par le glossaire : elle reste à valider.
        nature="ia", linked_to=[son.id], source_module=LINK_MODULE,
    )
    points.append(sens)
    son.linked_to.append(sens.id)
    return sens


def approve_all(points: list[Point]) -> list[Decision]:
    """Approuve les points en attente. Ne crée aucun point lié."""
    return [decide(points, p.id, "approuve", mode="approve_all")
            for p in points if p.status == Status.a_valider]
