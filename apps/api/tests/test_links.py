import pytest
from pydantic import ValidationError

from asaru.core.schemas import GlossaryEntry, LibrarySound, Point, PointType, Status
from asaru.validation.links import LINK_MODULE, add_cultural_note, approve_all, decide, set_sme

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


@pytest.mark.parametrize("chosen", ["youyous", "souk"])
def test_deciding_a_son_never_creates_a_sens_point(chosen):
    """Even a sound that references the glossary gets no note unless the user asks for one."""
    points = [son("pp_001", chosen)]
    decide(points, "pp_001", "approuve")
    assert len(points) == 1 and points[0].linked_to == []
    decide(points, "pp_001", "reecrit", {"gain_db": -10.0})
    assert len(points) == 1 and points[0].linked_to == []


def test_cultural_note_is_created_on_request_only():
    points = [son("pp_001", "youyous", Status.approuve)]
    sens = add_cultural_note(points, "pp_001", LIB, GLO)
    assert sens.type == PointType.sens and points == [points[0], sens]  # the SME is not a point
    assert (sens.start, sens.end) == (1.0, 2.5)
    assert sens.proposal["glossary_id"] == "zgharit" and sens.proposal["in_glossary"]
    assert sens.linked_to == ["pp_001"] and points[0].linked_to == [sens.id]
    assert sens.status == Status.a_valider and sens.source_module == LINK_MODULE
    assert sens.id == "pp_002"


def test_cultural_note_also_works_on_a_rewritten_son():
    points = [son("pp_001", "youyous")]
    decide(points, "pp_001", "reecrit", {"gain_db": -10.0})
    assert add_cultural_note(points, "pp_001", LIB, GLO).type == PointType.sens


def test_asking_twice_returns_the_same_note():
    points = [son("pp_001", "youyous", Status.approuve)]
    first = add_cultural_note(points, "pp_001", LIB, GLO)
    assert add_cultural_note(points, "pp_001", LIB, GLO) is first
    assert len(points) == 2 and len(points[0].linked_to) == 1


@pytest.mark.parametrize("chosen, status", [
    ("souk", Status.approuve),      # sound with no glossary entry
    (None, Status.approuve),        # nothing chosen
    ("youyous", Status.a_valider),  # not placed yet
    ("youyous", Status.rejete),     # not placed
])
def test_cultural_note_refused_when_not_possible(chosen, status):
    points = [son("pp_001", chosen, status)]
    with pytest.raises(ValueError):
        add_cultural_note(points, "pp_001", LIB, GLO)
    assert len(points) == 1 and points[0].linked_to == []


def test_cultural_note_unknown_point():
    with pytest.raises(KeyError):
        add_cultural_note([], "pp_001", LIB, GLO)


@pytest.mark.parametrize("sme", [None, ""])
def test_library_sound_cannot_exist_without_sme(sme):
    data = {"id": "muet", "fichier": "m.wav", "titre": "Sans SME"}
    if sme is not None:
        data["sme_fr"] = sme
    with pytest.raises(ValidationError):
        LibrarySound.model_validate(data)


def test_approve_all_creates_no_linked_points():
    points = [son("pp_001", "youyous"), son("pp_002", "souk")]
    decisions = approve_all(points)
    assert len(points) == 2 and all(p.linked_to == [] for p in points)
    assert all(p.status == Status.approuve for p in points)
    assert len(decisions) == 2 and all(d.mode == "approve_all" for d in decisions)
    assert approve_all(points) == []  # idempotent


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
    add_cultural_note(points, "pp_001", LIB, GLO)
    with pytest.raises(ValueError):
        set_sme(points, "pp_002", False)
