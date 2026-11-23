"""Décisions de validation et note culturelle jointe aux sons.

Un son de la bibliothèque peut être fourni avec une note culturelle, comme il est fourni avec
son SME ; beaucoup de sons n'en ont pas. Quand l'utilisateur place un son qui en a une, la note
rejoint le projet sous forme de point `sens` lié, à décider comme les autres : l'utilisateur
peut la rejeter et garder le son. La note suit le son : si le son est rejeté ou remplacé par un
autre, sa note est retirée du projet, quelle que soit la décision prise sur elle.
Le SME du son n'est pas un point : il rejoint la couche accessibilité à l'export (`set_sme`).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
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
PLACED = (Status.approuve, Status.reecrit)


class SoundWithdrawnError(ValueError):
    """The sound to place was withdrawn from the library (and was not already placed on this point)."""


def id_factory(points: list[Point], reserved: Iterable[str] = ()) -> Callable[[], str]:
    """Next free point ID. `reserved` holds IDs that must never be reused (e.g. those of removed
    notes still named in the decision log), so a decision log entry never points to another point."""
    n = max((int(i.split("_")[1]) for i in [*(p.id for p in points), *reserved]), default=0)

    def next_id() -> str:
        nonlocal n
        n += 1
        return f"pp_{n:03d}"

    return next_id


def decide(points: list[Point], point_id: str, decision: DecisionKind,
           new_proposal: dict | None = None, mode: str = "manuel",
           library: dict[str, LibrarySound] | None = None) -> Decision:
    """Applique une décision et conserve la proposition initiale lors d'une réécriture.

    Avec `library`, refuse de placer un son retiré de la bibliothèque, sauf s'il était déjà placé
    sur ce point (les projets qui l'ont placé le gardent)."""
    pt = next((p for p in points if p.id == point_id), None)
    if pt is None:
        raise KeyError("Élément introuvable : il a peut-être été supprimé.")
    if library is not None and pt.type == PointType.son and decision != "rejete":
        _ensure_placeable(pt, (new_proposal or {}) if decision == "reecrit" else {}, library)
    if decision == "reecrit":
        if not new_proposal:
            raise ValueError("Une réécriture demande une nouvelle proposition.")
        merged = {**pt.proposal, **new_proposal, "proposition_ia": pt.proposal}
        if merged.get("chosen") != pt.proposal.get("chosen"):
            merged.pop("sme_texte", None)  # the rewritten SME was for the previous sound
        validate_proposal(pt.type, merged)
        pt.proposal, pt.nature, pt.status = merged, "humain", Status.reecrit
    elif decision == "approuve":
        pt.status = Status.approuve
    else:
        pt.status = Status.rejete
    return Decision(point_id=pt.id, decision=decision, mode=mode)


def _ensure_placeable(pt: Point, new_proposal: dict, library: dict[str, LibrarySound]) -> None:
    target = new_proposal.get("chosen", pt.proposal.get("chosen"))
    record = library.get(target or "")
    if record is None or record.statut != "retire":
        return
    if pt.status in PLACED and pt.proposal.get("chosen") == target:
        return  # already placed before it was withdrawn: the project keeps it
    raise SoundWithdrawnError(f"Le son « {record.titre} » a été retiré de la bibliothèque : "
                              "il ne peut plus être placé.")


def sme_text(point: Point, record: LibrarySound) -> str:
    """Le SME d'un son placé : le texte réécrit pour ce projet, sinon celui du créateur. Seul endroit qui le dit."""
    return point.proposal.get("sme_texte") or record.sme_fr


def set_sme(points: list[Point], point_id: str, active: bool | None = None, text: str | None = None) -> Point:
    """Coche ou décoche le SME d'un son placé (couche accessibilité), et/ou le réécrit pour ce projet
    (`text` vide = retour au texte du créateur). Le texte doit déjà être validé. Ce n'est pas une décision
    sur le point : son statut ne change pas."""
    pt = next((p for p in points if p.id == point_id), None)
    if pt is None:
        raise KeyError("Élément introuvable : il a peut-être été supprimé.")
    if pt.type != PointType.son:
        raise ValueError("Seul un son a un sous-titre SME.")
    if active is not None:
        pt.proposal["sme_actif"] = active
    if text is not None:
        if text:
            pt.proposal["sme_texte"] = text
        else:
            pt.proposal.pop("sme_texte", None)
    return pt


def sound_note(record: LibrarySound, glossary: dict[str, GlossaryEntry]) -> dict | None:
    """La note culturelle fournie avec un son, ou None s'il n'en a pas.

    Seul endroit qui dit d'où vient la note d'un son : d'abord la note décidée par son créateur à la
    publication (`record.note`), sinon l'entrée du glossaire désignée par `glossary_ref` (sons de
    l'équipe).
    """
    if record.note is not None:
        n = record.note
        entry = glossary.get(n.glossary_id or "")
        return {"glossary_id": n.glossary_id, "term": n.term, "note_short": n.note_short,
                "note_long": n.note_long or n.note_short, "in_glossary": n.in_glossary,
                "note_source": "fiche_du_son", "redigee_par": n.redigee_par,
                "glossary_statut": entry.statut if entry else None, "sound_id": record.id}
    entry = glossary.get(record.glossary_ref or "")
    if entry is None:
        return None
    return {"glossary_id": entry.id, "term": entry.formes[0],
            "note_short": entry.note_courte, "note_long": entry.note_longue,
            "in_glossary": True, "note_source": "glossaire", "glossary_statut": entry.statut,
            "sound_id": record.id}


def _notes_of(points: list[Point], son: Point) -> list[Point]:
    return [p for p in points
            if p.type == PointType.sens and p.source_module == LINK_MODULE and son.id in p.linked_to]


def sync_sound_notes(points: list[Point], library: dict[str, LibrarySound],
                     glossary: dict[str, GlossaryEntry],
                     reserved: Iterable[str] = ()) -> tuple[list[Point], list[str]]:
    """Met les notes jointes en accord avec les sons placés (en place, idempotent).

    - son placé dont le son choisi a une note, sans note encore : la note est ajoutée (`a_valider`) ;
    - son rejeté (ou pas encore placé) : ses notes sont retirées ;
    - son replacé avec un autre son : la note de l'ancien son est retirée, celle du nouveau ajoutée.
    Une note que l'utilisateur a rejetée reste rejetée tant que le même son reste placé.
    Renvoie (notes créées, IDs des notes retirées).
    """
    next_id = id_factory(points, reserved)
    created: list[Point] = []
    removed: set[str] = set()
    for son in [p for p in points if p.type == PointType.son]:
        chosen = son.proposal.get("chosen")
        placed = son.status in PLACED and chosen
        for note in _notes_of(points, son):
            # Old notes have no `sound_id`: they belong to the sound chosen at the time.
            if not placed or note.proposal.get("sound_id", chosen) != chosen:
                removed.add(note.id)
        son.linked_to = [i for i in son.linked_to if i not in removed]
        if not placed:
            continue

        record = library.get(chosen) if chosen else None
        proposal = sound_note(record, glossary) if record else None
        if record is None or proposal is None or any(n.id not in removed for n in _notes_of(points, son)):
            continue
        note = Point(
            id=next_id(), project_id=son.project_id, type=PointType.sens,
            start=son.start, end=son.end,
            risk=f"Le son ajouté ({record.titre}) porte une référence culturelle à expliquer.",
            proposal=proposal,
            # Jointe au son, pas rédigée pour ce film : elle reste à décider.
            nature="ia", linked_to=[son.id], source_module=LINK_MODULE,
        )
        points.append(note)
        created.append(note)
        son.linked_to.append(note.id)

    points[:] = [p for p in points if p.id not in removed]
    return created, sorted(removed)


def approve_all(points: list[Point], library: dict[str, LibrarySound],
                glossary: dict[str, GlossaryEntry],
                reserved: Iterable[str] = ()) -> tuple[list[Decision], list[Point]]:
    """Approuve les points en attente, y compris les notes jointes aux sons ainsi placés."""
    decisions: list[Decision] = []
    created_all: list[Point] = []
    while True:
        for p in points:
            if p.status == Status.a_valider:
                try:
                    decisions.append(decide(points, p.id, "approuve", mode="approve_all", library=library))
                except SoundWithdrawnError:
                    continue  # a withdrawn sound: left for the user to replace or reject
        created, _ = sync_sound_notes(points, library, glossary, reserved)
        if not created:
            return decisions, created_all
        created_all += created
