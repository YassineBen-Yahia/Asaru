import pytest
from pydantic import ValidationError

from asaru.core.schemas import GlossaryEntry, LibrarySound, Point, PointType, Status
from asaru.validation.links import LINK_MODULE, apply_link_rules, approve_all, decide, set_sme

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


def test_approved_son_creates_linked_sens_only():
    points = [son("pp_001", "youyous", Status.approuve)]
    created = apply_link_rules(points, LIB, GLO)
    assert [p.type for p in created] == [PointType.sens]  # the SME is not a point
    sens = created[0]
    assert (sens.start, sens.end) == (1.0, 2.5)
    assert sens.proposal["glossary_id"] == "zgharit" and sens.proposal["in_glossary"]
    assert sens.linked_to == ["pp_001"] and points[0].linked_to == [sens.id]
    assert sens.status == Status.a_valider and sens.source_module == LINK_MODULE
    assert sens.id == "pp_002"


def test_rewritten_son_also_creates_links():
    points = [son("pp_001", "youyous")]
    decide(points, "pp_001", "reecrit", {"gain_db": -10.0})
    assert [p.type for p in apply_link_rules(points, LIB, GLO)] == [PointType.sens]


def test_son_without_glossary_ref_creates_nothing():
    points = [son("pp_001", "souk", Status.approuve)]
    assert apply_link_rules(points, LIB, GLO) == []


def test_applying_twice_creates_no_duplicates():
    points = [son("pp_001", "youyous", Status.approuve)]
    apply_link_rules(points, LIB, GLO)
    assert apply_link_rules(points, LIB, GLO) == []
    assert len(points) == 2
    assert len(points[0].linked_to) == 1


@pytest.mark.parametrize("status", [Status.rejete, Status.a_valider])
def test_rejected_or_pending_points_create_nothing(status):
    points = [son("pp_001", "youyous", status)]
    assert apply_link_rules(points, LIB, GLO) == []
    assert points[0].linked_to == []


def test_no_choice_creates_nothing():
    assert apply_link_rules([son("pp_001", None, Status.approuve)], LIB, GLO) == []


@pytest.mark.parametrize("sme", [None, ""])
def test_library_sound_cannot_exist_without_sme(sme):
    data = {"id": "muet", "fichier": "m.wav", "titre": "Sans SME"}
    if sme is not None:
        data["sme_fr"] = sme
    with pytest.raises(ValidationError):
        LibrarySound.model_validate(data)


def test_approve_all_approves_linked_points_too():
    points = [son("pp_001", "youyous"), son("pp_002", "souk")]
    decisions, created = approve_all(points, LIB, GLO)
    assert len(created) == 1
    assert all(p.status == Status.approuve for p in points)
    assert len(decisions) == 3 and all(d.mode == "approve_all" for d in decisions)
    # idempotent
    decisions2, created2 = approve_all(points, LIB, GLO)
    assert decisions2 == [] and created2 == []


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
    apply_link_rules(points, LIB, GLO)
    with pytest.raises(ValueError):
        set_sme(points, "pp_002", False)
