import pytest

from asaru.core.schemas import GlossaryEntry, LibrarySound, Point, PointType, Status
from asaru.validation.links import LINK_MODULE, apply_link_rules, approve_all, decide

LIB = {
    "youyous": LibrarySound(id="youyous", fichier="y.wav", titre="Youyous",
                            sme_fr="[Youyous au loin]", glossary_ref="zgharit"),
    "souk": LibrarySound(id="souk", fichier="s.wav", titre="Souk", sme_fr="[Brouhaha du souk]"),
    "muet": LibrarySound(id="muet", fichier="m.wav", titre="Sans SME"),
}
GLO = {"zgharit": GlossaryEntry(id="zgharit", formes=["zgharit"], type="son",
                                note_courte="Youyous : cris de joie.", note_longue="Long.")}


def son(pid, chosen, status=Status.a_valider):
    return Point(id=pid, project_id="t", type=PointType.son, start=1.0, end=2.5, risk="r",
                 proposal={"query": "q", "candidates": [{"library_id": chosen, "score": 1.0}],
                           "chosen": chosen, "gain_db": -6.0},
                 nature="ia", validator_role="ingenieur_son", status=status, source_module="foley")


def test_approved_son_creates_acces_and_sens():
    points = [son("pp_001", "youyous", Status.approuve)]
    created = apply_link_rules(points, LIB, GLO)
    assert [p.type for p in created] == [PointType.acces, PointType.sens]
    acces, sens = created
    assert (acces.start, acces.end) == (1.0, 2.5)
    assert acces.proposal["text_fr"] == "[Youyous au loin]"
    assert sens.proposal["glossary_id"] == "zgharit" and sens.proposal["in_glossary"]
    assert acces.linked_to == ["pp_001"] and sens.linked_to == ["pp_001"]
    assert set(points[0].linked_to) == {acces.id, sens.id}
    assert all(p.status == Status.a_valider and p.source_module == LINK_MODULE for p in created)
    assert acces.id == "pp_002" and sens.id == "pp_003"


def test_rewritten_son_also_creates_links():
    points = [son("pp_001", "souk")]
    decide(points, "pp_001", "reecrit", {"gain_db": -10.0})
    created = apply_link_rules(points, LIB, GLO)
    assert [p.type for p in created] == [PointType.acces]  # no glossary_ref -> no sens


def test_applying_twice_creates_no_duplicates():
    points = [son("pp_001", "youyous", Status.approuve)]
    apply_link_rules(points, LIB, GLO)
    assert apply_link_rules(points, LIB, GLO) == []
    assert len(points) == 3
    assert len(points[0].linked_to) == 2


@pytest.mark.parametrize("status", [Status.rejete, Status.a_valider])
def test_rejected_or_pending_points_create_nothing(status):
    points = [son("pp_001", "youyous", status)]
    assert apply_link_rules(points, LIB, GLO) == []
    assert points[0].linked_to == []


def test_record_without_sme_or_no_choice_creates_nothing():
    points = [son("pp_001", "muet", Status.approuve), son("pp_002", None, Status.approuve)]
    assert apply_link_rules(points, LIB, GLO) == []


def test_approve_all_approves_linked_points_too():
    points = [son("pp_001", "youyous"), son("pp_002", "souk")]
    decisions, created = approve_all(points, LIB, GLO)
    assert len(created) == 3
    assert all(p.status == Status.approuve for p in points)
    assert len(decisions) == 5 and all(d.mode == "approve_all" for d in decisions)
    # idempotent
    decisions2, created2 = approve_all(points, LIB, GLO)
    assert decisions2 == [] and created2 == []


def test_rewrite_keeps_ai_proposal_and_marks_human():
    p = Point(id="pp_001", project_id="t", type=PointType.langue, start=0, end=1, risk="r",
              proposal={"darija": "x", "fr": "ia", "confidence": 0.3}, nature="ia",
              validator_role="sous_titreuse", source_module="transcription")
    d = decide([p], "pp_001", "reecrit", {"fr": "humain"})
    assert p.status == Status.reecrit and p.nature == "humain"
    assert p.proposal["fr"] == "humain" and p.proposal["proposition_ia"]["fr"] == "ia"
    assert d.role == "sous_titreuse"
