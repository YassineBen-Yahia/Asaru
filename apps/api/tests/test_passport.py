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


def passport_for(points, modules=("subtitles", "foley", "culture"), title="Scène", cineaste="Amel", **kw) -> dict:
    project = Project(id="p", title=title, source_video="v.mp4", modules_resolved=list(modules))
    used = [(creator_sound(), "pp_001 à 1.00 s")]
    licences = {}
    return build_passport(project, points, [], used, {}, EXPORT_INFO, licences, cineaste, **kw)


def test_passport_who_did_what_ia_and_humain():
    p = passport_for([son_point(), sens_point()])
    assert p["qui_a_fait_quoi"] == [
        {"element": "Sous-titres", "mention": "générés par IA", "detail": "aucune relecture enregistrée",
         "ia": True},
        {"element": "Note culturelle", "mention": "réécrite par l'auteur·rice", "detail": "pp_002 : « zgharit »",
         "ia": False},
        {"element": "Son", "mention": "proposé par IA, choisi par l'auteur·rice", "detail": "Souk El Attarine",
         "ia": True},
        {"element": "SME", "mention": "écrits par le créateur du son", "detail": "Souk El Attarine", "ia": False},
    ]


def test_passport_ia_note_and_hors_proposition_sound():
    p = passport_for([son_point(nature="humain"), sens_point(nature="ia", status=Status.approuve)])
    by_element = {f["element"]: f for f in p["qui_a_fait_quoi"]}
    assert by_element["Note culturelle"]["mention"] == "brouillon IA, approuvé par l'auteur·rice"
    assert by_element["Note culturelle"]["ia"] is True
    assert by_element["Son"]["mention"] == "choisi par l'auteur·rice hors proposition"
    assert by_element["Son"]["ia"] is False


def test_passport_ignores_points_not_placed():
    p = passport_for([son_point(status=Status.a_valider), sens_point(status=Status.rejete)])
    assert {f["element"] for f in p["qui_a_fait_quoi"]} == {"Sous-titres"}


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
    assert p["energie"] == {"estimation": None, "mention": "non mesurée"}
    assert p["public"] is None
    assert all("consentement_entrainement" not in s for s in p["sons"])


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
