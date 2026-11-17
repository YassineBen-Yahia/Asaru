import pytest
from pydantic import ValidationError

from asaru.core.schemas import GlossaryEntry, LibrarySound, Point, PointType, Status
from asaru.validation.links import LINK_MODULE, approve_all, decide, set_sme, sync_sound_notes

LIB = {
    "youyous": LibrarySound(id="youyous", fichier="y.wav", titre="Youyous",
                            sme_fr="[Youyous au loin]", glossary_ref="zgharit"),
    "souk": LibrarySound(id="souk", fichier="s.wav", titre="Souk", sme_fr="[Brouhaha du souk]"),
}
GLO = {"zgharit": GlossaryEntry(id="zgharit", formes=["zgharit"], type="son",
                                note_courte="Youyous : cris de joie.", note_longue="Long.")}


def son(pid, chosen, status=Status.a_valider):
    return Point(id=pid, project_id="t", type=PointType.son, start=1.0, end=2.5, risk="r",
                 proposal={"query": "q", "candidates": [{"library_id": chosen, "score": 1.0}],
                           "chosen": chosen, "gain_db": -6.0},
                 nature="ia", status=status, source_module="foley")


def place(points, pid="pp_001", decision="approuve", proposal=None, reserved=()):
    decide(points, pid, decision, proposal)
    return sync_sound_notes(points, LIB, GLO, reserved)


def notes(points):
    return [p for p in points if p.type == PointType.sens]


def test_placing_a_sound_with_a_note_brings_the_note():
    points = [son("pp_001", "youyous")]
    created, removed = place(points)
    assert removed == [] and points == [points[0], created[0]]  # the SME is not a point
    sens = created[0]
    assert sens.type == PointType.sens and (sens.start, sens.end) == (1.0, 2.5)
    assert sens.proposal["glossary_id"] == "zgharit" and sens.proposal["sound_id"] == "youyous"
    assert sens.linked_to == ["pp_001"] and points[0].linked_to == [sens.id]
    assert sens.status == Status.a_valider and sens.source_module == LINK_MODULE
    assert sens.id == "pp_002"


def test_placing_a_sound_without_a_note_adds_nothing():
    points = [son("pp_001", "souk")]
    assert place(points) == ([], [])
    assert len(points) == 1 and points[0].linked_to == []


def test_rewritten_sound_also_brings_its_note():
    points = [son("pp_001", "youyous")]
    created, _ = place(points, decision="reecrit", proposal={"gain_db": -10.0})
    assert [p.type for p in created] == [PointType.sens]


def test_syncing_twice_creates_no_duplicates():
    points = [son("pp_001", "youyous")]
    place(points)
    assert sync_sound_notes(points, LIB, GLO) == ([], [])
    assert len(points) == 2 and len(points[0].linked_to) == 1


def test_rejecting_the_note_keeps_the_sound():
    points = [son("pp_001", "youyous")]
    (note,), _ = place(points)
    decide(points, note.id, "rejete")
    assert sync_sound_notes(points, LIB, GLO) == ([], [])  # not re-proposed while the sound stays
    assert points[0].status == Status.approuve and note.status == Status.rejete


@pytest.mark.parametrize("note_decision", ["a_valider", "approuve", "rejete"])
def test_rejecting_the_sound_removes_its_note(note_decision):
    points = [son("pp_001", "youyous")]
    (note,), _ = place(points)
    if note_decision != "a_valider":
        decide(points, note.id, note_decision)
    created, removed = place(points, decision="rejete")
    assert created == [] and removed == [note.id]
    assert notes(points) == [] and points[0].linked_to == []


def test_replacing_the_sound_swaps_its_note():
    points = [son("pp_001", "youyous")]
    (note,), _ = place(points)
    created, removed = place(points, decision="reecrit", proposal={"chosen": "souk"})
    assert created == [] and removed == [note.id] and notes(points) == []
    created, removed = place(points, decision="reecrit", proposal={"chosen": "youyous"})
    assert [n.proposal["sound_id"] for n in created] == ["youyous"] and removed == []


def test_a_withdrawn_note_id_is_never_reused():
    points = [son("pp_001", "youyous")]
    (note,), _ = place(points)
    place(points, decision="rejete")
    (again,), _ = place(points, reserved=[note.id])
    assert again.id != note.id and again.status == Status.a_valider


def test_pending_sound_has_no_note():
    points = [son("pp_001", "youyous")]
    assert sync_sound_notes(points, LIB, GLO) == ([], [])


def test_no_choice_creates_nothing():
    points = [son("pp_001", None)]
    assert place(points) == ([], [])


@pytest.mark.parametrize("sme", [None, ""])
def test_library_sound_cannot_exist_without_sme(sme):
    data = {"id": "muet", "fichier": "m.wav", "titre": "Sans SME"}
    if sme is not None:
        data["sme_fr"] = sme
    with pytest.raises(ValidationError):
        LibrarySound.model_validate(data)


def test_approve_all_approves_the_notes_of_placed_sounds_too():
    points = [son("pp_001", "youyous"), son("pp_002", "souk")]
    decisions, created = approve_all(points, LIB, GLO)
    assert len(created) == 1 and len(points) == 3
    assert all(p.status == Status.approuve for p in points)
    assert len(decisions) == 3 and all(d.mode == "approve_all" for d in decisions)
    assert approve_all(points, LIB, GLO) == ([], [])  # idempotent


def test_rewrite_keeps_ai_proposal_and_marks_human():
    p = Point(id="pp_001", project_id="t", type=PointType.sens, start=0, end=1, risk="r",
              proposal={"glossary_id": None, "term": "x", "note_short": "ia", "note_long": "l",
                        "in_glossary": False},
              nature="ia", source_module="culture")
    d = decide([p], "pp_001", "reecrit", {"note_short": "humain"})
    assert p.status == Status.reecrit and p.nature == "humain"
    assert p.proposal["note_short"] == "humain" and p.proposal["proposition_ia"]["note_short"] == "ia"
    assert d.decision == "reecrit" and "role" not in d.model_dump()


def test_sme_can_be_unchecked_without_changing_the_decision():
    points = [son("pp_001", "youyous", Status.approuve)]
    set_sme(points, "pp_001", False)
    assert points[0].proposal["sme_actif"] is False and points[0].status == Status.approuve
    set_sme(points, "pp_001", True)
    assert points[0].proposal["sme_actif"] is True


def test_sme_toggle_refuses_sens_points():
    points = [son("pp_001", "youyous", Status.approuve)]
    sync_sound_notes(points, LIB, GLO)
    with pytest.raises(ValueError):
        set_sme(points, "pp_002", False)
