"""Passport content: who did what (AI or human), status, energy, public link, QR, no consent, no price."""

import json

from asaru.core.schemas import Point, PointType, Project, Status
from asaru.export.passport import PublicInfo, build_passport, write_passport
from asaru.export.qr import qr_svg

from .test_library import creator_sound

EXPORT_INFO = {"video": "x.mp4", "audio": "a", "pistes": [], "fichiers": [], "avertissements": [], "duree_s": 1.0}


def son_point(nature="ia", status=Status.approuve, sme_actif=True) -> Point:
    return Point(id="pp_001", project_id="p", type=PointType.son, start=1.0, end=2.0, risk="r",
                 proposal={"chosen": "souk-attarine", "sme_actif": sme_actif}, nature=nature, status=status,
                 source_module="foley")


def sens_point(nature="humain", status=Status.reecrit) -> Point:
    return Point(id="pp_002", project_id="p", type=PointType.sens, start=3.0, end=4.0, risk="r",
                 proposal={"glossary_id": None, "term": "zgharit", "note_short": "n", "note_long": "l",
                           "in_glossary": False},
                 nature=nature, status=status, source_module="culture")


def passport_for(points, modules=("subtitles", "foley", "culture"), title="Scène", cineaste="Amel", extra_sounds=(),
                 **kw) -> dict:
    project = Project(id="p", title=title, source_video="v.mp4", modules_resolved=list(modules))
    used = [(creator_sound(), "pp_001 à 1.00 s"), *((creator_sound(id=s, titre=s), "pp_020") for s in extra_sounds)]
    licences = {}
    return build_passport(project, points, [], used, {}, EXPORT_INFO, licences, cineaste, **kw)


def test_passport_who_did_what_ia_and_humain():
    p = passport_for([son_point(), sens_point()])
    assert p["qui_a_fait_quoi"] == [
        {"element": "Sous-titres", "mention": "générés par IA", "detail": "aucune relecture enregistrée",
         "ia": True},
        {"element": "Note culturelle", "mention": "réécrite par l'auteur·rice", "detail": "pp_002 : « zgharit »",
         "ia": False},
        # the author rewrote the AI's note: the words are theirs, the moment is still the AI's
        {"element": "Note culturelle", "mention": "moment signalé par l'IA", "detail": "pp_002 : « zgharit »",
         "ia": True},
        {"element": "Son", "mention": "proposé par IA, choisi par l'auteur·rice", "detail": "Souk El Attarine",
         "ia": True},
        {"element": "SME", "mention": "écrits par le créateur du son", "detail": "Souk El Attarine", "ia": False},
        {"element": "Propositions de l'IA", "mention": "sons", "detail": "1 proposée : 1 retenue telle quelle",
         "ia": True},
        {"element": "Propositions de l'IA", "mention": "notes culturelles", "detail": "1 proposée : 1 réécrite",
         "ia": True},
    ]


def facts_of(p: dict, element: str) -> list[dict]:
    return [f for f in p["qui_a_fait_quoi"] if f["element"] == element]


def test_passport_ia_note_and_hors_proposition_sound():
    p = passport_for([son_point(nature="humain"), sens_point(nature="ia", status=Status.approuve)])
    (note,) = facts_of(p, "Note culturelle")
    assert note["mention"] == "brouillon IA, approuvé par l'auteur·rice" and note["ia"] is True
    chosen, spotted = facts_of(p, "Son")
    assert chosen["mention"] == "choisi par l'auteur·rice hors proposition" and chosen["ia"] is False
    assert spotted["mention"] == "moment signalé par l'IA" and spotted["ia"] is True  # the AI still found the moment


def test_passport_ignores_points_not_placed_but_counts_what_the_ai_proposed():
    p = passport_for([son_point(status=Status.a_valider), sens_point(status=Status.rejete)])
    assert {f["element"] for f in p["qui_a_fait_quoi"]} == {"Sous-titres", "Propositions de l'IA"}
    assert [f["detail"] for f in facts_of(p, "Propositions de l'IA")] == [
        "1 proposée : 1 laissée sans réponse", "1 proposée : 1 rejetée"]


# --- the author replaces what the AI proposed: the passport still says who spotted the moment ------------------------


def rejected_ai_sound(start=10.0, end=20.0, candidates=("souk-attarine",)) -> Point:
    return Point(id="pp_010", project_id="p", type=PointType.son, start=start, end=end, risk="r", nature="ia",
                 proposal={"chosen": None, "candidates": [{"library_id": c, "score": 1.0} for c in candidates]},
                 status=Status.rejete, source_module="foley")


def manual_sound(start=10.0, end=20.0, chosen="souk-attarine") -> Point:
    return Point(id="pp_020", project_id="p", type=PointType.son, start=start, end=end, risk="r", nature="humain",
                 proposal={"chosen": chosen, "sme_actif": True}, status=Status.approuve, source_module="manuel")


def test_rejecting_an_ai_sound_then_adding_the_same_by_hand_does_not_hide_the_ai():
    p = passport_for([rejected_ai_sound(), manual_sound()], modules=("foley",))
    by_hand, spotted = facts_of(p, "Son")
    assert by_hand["mention"] == "ajouté par l'auteur·rice" and by_hand["ia"] is False
    assert spotted["mention"] == "moment signalé par l'IA" and spotted["ia"] is True
    assert "pp_010 rejetée" in spotted["detail"] and "même son que proposé" in spotted["detail"]
    (funnel,) = facts_of(p, "Propositions de l'IA")
    assert funnel["detail"] == "1 proposée : 1 rejetée ; 1 ajoutée à la main (dont 1 sur un moment signalé par l'IA)"
    from asaru.registry.store import contributions_ia
    assert contributions_ia(p)["sons"] is True


def test_a_different_sound_on_a_moment_the_ai_spotted_is_the_authors_choice_but_the_ais_moment():
    p = passport_for([rejected_ai_sound(), manual_sound(chosen="autre")], modules=("foley",),
                     extra_sounds=("autre",))
    spotted = facts_of(p, "Son")[1]
    assert spotted["detail"].endswith("(proposition pp_010 rejetée)")  # not « même son que proposé »


def test_a_sound_elsewhere_is_not_credited_to_the_ai():
    p = passport_for([rejected_ai_sound(), manual_sound(start=50, end=55)], modules=("foley",))
    assert [f["mention"] for f in facts_of(p, "Son")] == ["ajouté par l'auteur·rice"]
    assert facts_of(p, "Propositions de l'IA")[0]["detail"] == "1 proposée : 1 rejetée ; 1 ajoutée à la main"


def test_a_slight_overlap_is_not_enough():
    # 1 s of a 5 s sound on a 10 s AI moment: 20 % of the shorter range, under the 25 % threshold
    p = passport_for([rejected_ai_sound(10, 20), manual_sound(19, 24)], modules=("foley",))
    assert [f["mention"] for f in facts_of(p, "Son")] == ["ajouté par l'auteur·rice"]
    p = passport_for([rejected_ai_sound(10, 20), manual_sound(18, 23)], modules=("foley",))  # 2 s of 5 s: 40 %
    assert len(facts_of(p, "Son")) == 2


def test_dragging_the_sound_onto_the_moment_does_not_dodge_the_link():
    # the link is computed from the final range, at export
    p = passport_for([rejected_ai_sound(10, 20), manual_sound(12, 18)], modules=("foley",))
    assert len(facts_of(p, "Son")) == 2


def test_the_ai_range_is_the_one_it_proposed_not_where_the_author_moved_it():
    ai = rejected_ai_sound(60, 70)
    ai.proposal["intervalle_ia"] = [10.0, 20.0]  # the author dragged the rejected proposal away
    assert len(facts_of(passport_for([ai, manual_sound(10, 20)], modules=("foley",)), "Son")) == 2


def test_an_ai_proposal_added_after_the_authors_own_sound_did_not_inspire_it():
    from asaru.core.schemas import Decision, Job

    late_job = Job(module="foley", status="termine", finished_at="2026-02-02T10:00:00+00:00")
    early = Decision(point_id="pp_020", decision="approuve", at="2026-02-01T10:00:00+00:00", mode="manuel")
    project = Project(id="p", source_video="v.mp4", modules_resolved=["foley"], jobs=[late_job])
    p = build_passport(project, [rejected_ai_sound(), manual_sound()], [early],
                       [(creator_sound(), "pp_020")], {}, EXPORT_INFO, {}, None)
    assert [f["mention"] for f in facts_of(p, "Son")] == ["ajouté par l'auteur·rice"]
    # the AI proposal predates the author's sound: linked
    early_job = late_job.model_copy(update={"finished_at": "2026-01-31T10:00:00+00:00"})
    project = project.model_copy(update={"jobs": [early_job]})
    p = build_passport(project, [rejected_ai_sound(), manual_sound()], [early],
                       [(creator_sound(), "pp_020")], {}, EXPORT_INFO, {}, None)
    assert len(facts_of(p, "Son")) == 2


def test_a_note_written_by_hand_over_a_moment_the_ai_spotted_says_so_and_stays_private_in_the_registry():
    from asaru.registry.store import public_snapshot

    ai = Point(id="pp_030", project_id="p", type=PointType.sens, start=3.0, end=4.0, risk="r", nature="ia",
               proposal={"glossary_id": None, "term": "zgharit", "note_short": "n", "note_long": "l",
                         "in_glossary": False},
               status=Status.rejete, source_module="culture")
    mine = Point(id="pp_031", project_id="p", type=PointType.sens, start=3.2, end=3.9, risk="r", nature="humain",
                 proposal={"glossary_id": None, "term": "mot", "note_short": "n", "note_long": "l",
                           "in_glossary": False},
                 status=Status.approuve, source_module="manuel")
    p = passport_for([ai, mine], modules=("culture",), empreinte={"algorithme": "sha256", "valeur": "f" * 64,
                                                                  "fichiers": {}})
    assert [(f["mention"], f["ia"]) for f in facts_of(p, "Note culturelle")] == [
        ("ajoutée par l'auteur·rice", False), ("moment signalé par l'IA", True)]
    snap = public_snapshot(p)
    assert all(f["detail"] == "—" for f in snap["qui_a_fait_quoi"] if f["element"] == "Note culturelle")
    assert all("zgharit" not in f["detail"] and "mot" not in f["detail"] for f in snap["qui_a_fait_quoi"]
               if f["element"] == "Propositions de l'IA")


def test_a_sound_of_another_kind_or_a_linked_note_is_never_tied_to_the_ai():
    note_for_sound = Point(id="pp_040", project_id="p", type=PointType.sens, start=10, end=20, risk="r", nature="ia",
                           proposal={"glossary_id": None, "term": "t", "note_short": "n", "note_long": "l",
                                     "in_glossary": False, "sound_id": "souk-attarine"},
                           status=Status.approuve, source_module="regle_de_lien", linked_to=["pp_020"])
    p = passport_for([rejected_ai_sound(), note_for_sound], modules=("foley",))
    assert [f["mention"] for f in facts_of(p, "Note culturelle")] == ["brouillon IA, approuvé par l'auteur·rice"]


def test_no_proposals_row_when_the_ai_proposed_nothing():
    p = passport_for([manual_sound()], modules=("subtitles",))
    assert facts_of(p, "Propositions de l'IA") == [] and [f["ia"] for f in facts_of(p, "Son")] == [False]


def test_passport_sme_skipped_when_sme_actif_false():
    p = passport_for([son_point(sme_actif=False)])
    assert "SME" not in {f["element"] for f in p["qui_a_fait_quoi"]}
    assert "Son" in {f["element"] for f in p["qui_a_fait_quoi"]}


def test_passport_subtitles_line_only_with_subtitles_module():
    p = passport_for([], modules=("foley",))
    assert "Sous-titres" not in {f["element"] for f in p["qui_a_fait_quoi"]}


def test_passport_static_fields():
    p = passport_for([son_point()])
    assert p["statut"] == "valide"
    assert p["energie"] == {
        "emissions_gco2e": None,
        "facteur_gco2e_kwh": 560.0,
        "pays": "Tunisie",
        "annee": 2025,
        "modules": [],
        "mention": "non mesurée",
    }
    assert p["public"] is None
    assert all("consentement_entrainement" not in s for s in p["sons"])


def test_passport_exposes_carbon_not_raw_energy_and_includes_export():
    project = Project(
        id="p", source_video="v.mp4", modules_resolved=["subtitles"],
        energy={"version_methode": "1.0", "modules": [
            {"module": "subtitles", "wh": 10.0, "duration_s": 4.0, "status": "mesure_locale_partielle"},
            {"module": "export", "wh": 5.0, "duration_s": 6.0, "status": "mesure_locale_partielle"},
        ]},
    )
    p = build_passport(project, [], [], [], {}, EXPORT_INFO, {}, None)
    assert p["energie"]["emissions_gco2e"] == 8.4
    assert p["energie"]["modules"] == [
        {"module": "subtitles", "emissions_gco2e": 5.6, "duration_s": 4.0, "status": "mesure_locale_partielle"},
        {"module": "export", "emissions_gco2e": 2.8, "duration_s": 6.0, "status": "mesure_locale_partielle"},
    ]
    assert all("wh" not in module for module in p["energie"]["modules"])


def test_passport_keeps_an_unmeasured_export_visible():
    project = Project(
        id="p", source_video="v.mp4",
        energy={"version_methode": "1.0", "modules": [
            {"module": "export", "wh": None, "duration_s": 6.0, "status": "non_mesure"},
        ]},
    )
    p = build_passport(project, [], [], [], {}, EXPORT_INFO, {}, None)
    assert p["energie"]["emissions_gco2e"] is None
    assert p["energie"]["modules"] == [
        {"module": "export", "emissions_gco2e": None, "duration_s": 6.0, "status": "non_mesure"},
    ]


def test_write_passport_html_renders_an_unmeasured_module(tmp_path):
    project = Project(
        id="p", source_video="v.mp4",
        energy={"version_methode": "1.0", "modules": [
            {"module": "export", "wh": None, "duration_s": 6.0, "status": "non_mesure"},
        ]},
    )
    passport = build_passport(project, [], [], [], {}, EXPORT_INFO, {}, None)

    _, html_path = write_passport(passport, tmp_path)

    assert "non_mesure" in html_path.read_text(encoding="utf-8")


def test_passport_has_no_consent_text():
    assert "consentement" not in json.dumps(passport_for([son_point()]))


def test_passport_public_info():
    p = passport_for([], public=PublicInfo("abc123", "http://x/registre/abc123", "2026-12-01"))
    assert p["public"] == {"id": "abc123", "lien": "http://x/registre/abc123", "publie_le": "2026-12-01",
                           "scelle": False}


def test_write_passport_html_has_qr_hash_and_escapes(tmp_path):
    empreinte = {"algorithme": "sha256", "valeur": "f" * 64, "fichiers": {"fr.srt": "e" * 64}}
    evil = "<script>alert(1)</script>"
    p = passport_for([son_point()], title=evil, cineaste=evil,
                     public=PublicInfo("abc123", "http://x/registre/abc123", "2026-12-01"), empreinte=empreinte)
    _, html_path = write_passport(p, tmp_path)
    html = html_path.read_text(encoding="utf-8")
    assert "<svg" in html
    assert "f" * 64 in html and "non mesurée" in html and "2026-12-01" in html
    assert evil not in html and "&lt;script&gt;" in html


def test_write_passport_html_without_public_has_no_qr(tmp_path):
    _, html_path = write_passport(passport_for([son_point()]), tmp_path)
    assert "<svg" not in html_path.read_text(encoding="utf-8")


def test_qr_svg_starts_with_svg():
    svg = qr_svg("http://localhost:3000/registre/abc123")
    assert svg.startswith("<svg") and "<script" not in svg


def test_passport_says_when_the_author_adjusted_the_timing_of_a_sound_or_a_note():
    from asaru.core.schemas import SubtitleLine

    son = son_point()
    son.proposal["intervalle_ia"] = [0.5, 1.5]  # the AI proposed another range
    note = sens_point(nature="ia", status=Status.approuve)
    note.proposal["intervalle_ia"] = [3.0, 4.0]  # moved, then put back: nothing to say
    lines = [SubtitleLine(index=1, start=1, end=2, darija="", fr="a", start_ia=0.8, end_ia=2.2),
             SubtitleLine(index=2, start=3, end=4, darija="", fr="b", start_ia=3, end_ia=4),
             SubtitleLine(index=3, start=5, end=6, darija="", fr="c")]
    facts = passport_for([son, note], lines=lines)["qui_a_fait_quoi"]
    timing = [f for f in facts if "ajusté" in f["mention"]]
    assert {(f["element"], f["mention"]) for f in timing} == {
        ("Sous-titres", "horaires ajustés par l'auteur·rice"),
        ("Son", "moment ajusté par l'auteur·rice"),
    }
    assert all(f["ia"] is False for f in timing)
    subs = next(f for f in timing if f["element"] == "Sous-titres")
    assert subs["detail"].startswith("1 ligne(s) sur 3")
    # the words stay the AI's: the existing line says so
    assert any(f["element"] == "Sous-titres" and f["mention"] == "générés par IA" for f in facts)


def test_passport_subtitles_written_by_hand_are_not_credited_to_the_ai():
    from asaru.core.schemas import SubtitleLine

    lines = [SubtitleLine(index=1, start=1, end=2, darija="", fr="a", nature="humain"),
             SubtitleLine(index=2, start=3, end=4, darija="", fr="b", nature="humain")]
    p = passport_for([], modules=(), lines=lines)
    subs = [f for f in p["qui_a_fait_quoi"] if f["element"] == "Sous-titres"]
    assert subs == [{"element": "Sous-titres", "mention": "écrits par l'auteur·rice",
                     "detail": "2 ligne(s) écrite(s) à la main", "ia": False}]
    assert p["modules"]["executes"] == []
