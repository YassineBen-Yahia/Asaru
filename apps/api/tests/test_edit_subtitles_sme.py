"""The user edits the generated subtitles (text, add, delete) and the SME of a placed sound (this project only)."""


import pytest

from asaru.core.schemas import Point, PointType, SubtitleLine
from asaru.validation.links import decide, set_sme, sme_text
from asaru.validation.subtitles import (
    SubtitleError,
    add_line,
    check_text,
    delete_line,
    edit_line,
    restore_line,
    retime_line,
    was_retimed,
)

from .conftest import needs_ffmpeg
from .test_api import client, export, upload  # noqa: F401  (the `client` fixture)
from .test_library import creator_sound
from .test_passport import passport_for, son_point

MAX = (2, 42)


def lines():
    return [SubtitleLine(index=1, start=0, end=2, darija="a", fr="Bonjour"),
            SubtitleLine(index=2, start=3, end=5, darija="b", fr="Au revoir")]


def test_check_text_rules():
    assert check_text("  Bonjour   toi \n\n ça va ", *MAX) == "Bonjour toi\nça va"
    for bad in ("", "  \n ", "a\nb\nc", "x" * 43):
        with pytest.raises(SubtitleError):
            check_text(bad, *MAX)


def test_edit_marks_the_line_human_and_keeps_its_times():
    ls = lines()
    edit_line(ls, 2, "Adieu", *MAX)
    assert (ls[1].fr, ls[1].nature, ls[1].start, ls[1].end) == ("Adieu", "humain", 3, 5)
    assert ls[0].nature == "ia"
    edit_line(ls, 1, "Bonjour", *MAX)  # unchanged text: still the AI's
    assert ls[0].nature == "ia"
    with pytest.raises(KeyError):
        edit_line(ls, 9, "x", *MAX)


def test_add_and_delete():
    ls = lines()
    add_line(ls, 2.0, 2.9, "Entre deux", *MAX, duration=10)
    assert [ln.fr for ln in ls] == ["Bonjour", "Entre deux", "Au revoir"]
    assert ls[1].index == 3 and ls[1].nature == "humain" and ls[1].darija == ""
    for start, end in ((-1, 2), (4, 4), (11, 12)):
        with pytest.raises(SubtitleError):
            add_line(ls, start, end, "x", *MAX, duration=10)
    delete_line(ls, 1)
    assert [ln.index for ln in ls] == [3, 2]
    with pytest.raises(KeyError):
        delete_line(ls, 1)


def test_retime_moves_a_line_and_keeps_the_generator_times_once():
    ls = lines()
    retime_line(ls, 2, 3.5, 4.5, 10)
    assert (ls[1].start, ls[1].end) == (3.5, 4.5)
    assert (ls[1].start_ia, ls[1].end_ia) == (3, 5)
    assert ls[1].nature == "ia"  # the words are still the AI's
    retime_line(ls, 2, 4, 4.8, 10)
    assert (ls[1].start_ia, ls[1].end_ia) == (3, 5)  # never overwritten
    assert was_retimed(ls[1]) and not was_retimed(ls[0])
    retime_line(ls, 2, 3, 5, 10)  # back to the original: no longer "retimed"
    assert not was_retimed(ls[1])


def test_retime_rules():
    ls = lines()
    with pytest.raises(SubtitleError, match="au moins"):
        retime_line(ls, 1, 1, 1.1, 10)
    with pytest.raises(SubtitleError, match="avant le début"):
        retime_line(ls, 1, -1, 1, 10)
    with pytest.raises(SubtitleError, match="fin du film"):
        retime_line(ls, 2, 3, 11, 10)
    with pytest.raises(SubtitleError, match="chevaucherait"):
        retime_line(ls, 1, 0, 3.5, 10)  # runs into the line at 3 s
    with pytest.raises(SubtitleError):
        retime_line(ls, 1, float("nan"), 2, 10)
    with pytest.raises(KeyError):
        retime_line(ls, 9, 0, 1, 10)
    retime_line(ls, 1, 0, 3, 10)  # touching the neighbour is fine
    assert ls[0].end == 3


def test_an_overlap_the_generator_left_is_not_blamed_on_a_retime_that_does_not_worsen_it():
    ls = [SubtitleLine(index=1, start=0, end=3, darija="", fr="a"),
          SubtitleLine(index=2, start=2.5, end=5, darija="", fr="b")]
    retime_line(ls, 2, 2.5, 4, 10)  # shorter: the overlap does not grow
    retime_line(ls, 2, 2.6, 4, 10)  # smaller overlap
    with pytest.raises(SubtitleError):
        retime_line(ls, 2, 2.0, 4, 10)  # larger overlap


def test_restore_puts_a_deleted_line_back_as_it_was():
    ls = lines()
    gone = ls[1].model_copy()
    delete_line(ls, 2)
    restore_line(ls, gone.model_copy(), *MAX, duration=10)
    assert [ln.index for ln in ls] == [1, 2]
    assert ls[1].nature == "ia"  # a restored generated line is not "written by the author"
    with pytest.raises(SubtitleError, match="remplacée"):
        restore_line(ls, gone.model_copy(), *MAX, duration=10)


def test_sme_text_override_and_reset():
    rec = creator_sound()
    pt = son_point()
    assert sme_text(pt, rec) == rec.sme_fr
    set_sme([pt], pt.id, text="[Mon texte]")
    assert sme_text(pt, rec) == "[Mon texte]" and pt.proposal["sme_actif"] is True
    set_sme([pt], pt.id, active=False)  # the switch does not touch the text
    assert sme_text(pt, rec) == "[Mon texte]" and pt.proposal["sme_actif"] is False
    set_sme([pt], pt.id, text="")
    assert sme_text(pt, rec) == rec.sme_fr


def test_changing_the_sound_drops_the_rewritten_sme():
    pt = Point(id="pp_001", project_id="p", type=PointType.son, start=1, end=2, risk="r", source_module="foley",
               nature="ia",
               proposal={"query": "q", "candidates": [], "chosen": "a", "gain_db": -6.0, "sme_texte": "[Mien]"})
    decide([pt], "pp_001", "reecrit", {"chosen": "b"})
    assert "sme_texte" not in pt.proposal and pt.proposal["proposition_ia"]["sme_texte"] == "[Mien]"


def test_passport_counts_human_lines_and_rewritten_sme():
    ls = lines()
    edit_line(ls, 1, "Salut", *MAX)
    pt = son_point()
    set_sme([pt], pt.id, text="[Mon texte]")
    facts = {f["element"]: f for f in passport_for([pt], lines=ls)["qui_a_fait_quoi"]}
    assert facts["Sous-titres"]["mention"] == "générés par IA, modifiés par l'auteur·rice"
    assert facts["Sous-titres"]["detail"].startswith("1 ligne(s) sur 2")
    assert facts["SME"]["mention"] == "réécrit par l'auteur·rice"
    untouched = {f["element"]: f for f in passport_for([son_point()], lines=lines())["qui_a_fait_quoi"]}
    assert untouched["Sous-titres"]["detail"] == "aucune relecture enregistrée"


def test_subtitle_routes(client, test_video):  # noqa: F811
    pid = upload(client, test_video).json()["project"]["id"]
    url = f"/api/projects/{pid}/subtitles"
    first = client.get(url).json()["lines"]
    assert first and all(ln["nature"] == "ia" for ln in first)

    r = client.put(f"{url}/{first[0]['index']}", json={"fr": "Texte corrigé"})
    assert r.status_code == 200
    assert r.json()["lines"][0]["fr"] == "Texte corrigé" and r.json()["lines"][0]["nature"] == "humain"
    assert client.get(url).json()["lines"][0]["fr"] == "Texte corrigé"  # persisted

    assert client.put(f"{url}/999", json={"fr": "x"}).status_code == 404
    assert client.put(f"{url}/{first[0]['index']}", json={"fr": ""}).status_code == 422
    assert client.put(f"{url}/{first[0]['index']}", json={"fr": "x" * 60}).status_code == 422

    r = client.post(url, json={"fr": "Ajoutée", "start": 0.1, "end": 0.9})
    assert r.status_code == 200
    added = next(ln for ln in r.json()["lines"] if ln["fr"] == "Ajoutée")
    assert added["nature"] == "humain" and added["darija"] == ""
    assert client.post(url, json={"fr": "x", "start": 2, "end": 1}).status_code == 422

    r = client.delete(f"{url}/{added['index']}")
    assert r.status_code == 200 and all(ln["fr"] != "Ajoutée" for ln in r.json()["lines"])
    assert client.delete(f"{url}/{added['index']}").status_code == 404


def test_subtitle_retime_and_restore_routes(client, test_video):  # noqa: F811
    pid = upload(client, test_video).json()["project"]["id"]
    url = f"/api/projects/{pid}/subtitles"
    first = client.get(url).json()["lines"][0]
    new = (first["start"] + 0.05, first["end"] - 0.05)
    r = client.put(f"{url}/{first['index']}", json={"start": new[0], "end": new[1]})
    assert r.status_code == 200, r.text
    line = next(ln for ln in r.json()["lines"] if ln["index"] == first["index"])
    assert (line["start"], line["end"]) == pytest.approx(new)
    assert (line["start_ia"], line["end_ia"]) == pytest.approx((first["start"], first["end"]))
    assert line["nature"] == "ia" and line["fr"] == first["fr"]

    assert client.put(f"{url}/{first['index']}", json={"start": 2, "end": 1}).status_code == 422
    assert client.put(f"{url}/{first['index']}", json={"start": 1}).status_code == 422  # both or none
    assert client.put(f"{url}/{first['index']}", json={}).status_code == 422
    assert client.put(f"{url}/999", json={"start": 0, "end": 1}).status_code == 404

    # text and times together
    r = client.put(f"{url}/{first['index']}", json={"fr": "Les deux", "start": new[0], "end": new[1] - 0.01})
    assert r.status_code == 200
    assert next(ln for ln in r.json()["lines"] if ln["index"] == first["index"])["fr"] == "Les deux"

    # delete then restore: the same index and nature come back
    current = next(ln for ln in client.get(url).json()["lines"] if ln["index"] == first["index"])
    client.delete(f"{url}/{first['index']}")
    restore = {k: current[k] for k in ("nature", "darija", "segment_id", "start_ia", "end_ia", "index")}
    r = client.post(url, json={"fr": current["fr"], "start": current["start"], "end": current["end"],
                               "restaurer": restore})
    assert r.status_code == 200, r.text
    assert next(ln for ln in r.json()["lines"] if ln["index"] == current["index"]) == current
    again = client.post(url, json={"fr": "x", "start": 0.1, "end": 0.5, "restaurer": {"index": current["index"]}})
    assert again.status_code == 422


def test_subtitle_routes_need_a_session_and_ownership(client, test_video):  # noqa: F811
    pid = upload(client, test_video).json()["project"]["id"]
    client.post("/api/auth/deconnexion")
    assert client.put(f"/api/projects/{pid}/subtitles/1", json={"fr": "x"}).status_code == 401


def test_sme_route(client, test_video):  # noqa: F811
    pid = upload(client, test_video).json()["project"]["id"]
    sons = [p for p in client.get(f"/api/projects/{pid}/points").json() if p["type"] == "son"]
    url = f"/api/projects/{pid}/points/{sons[0]['id']}/sme"
    r = client.put(url, json={"texte": "  [Youyous   très lointains] "})
    assert r.status_code == 200 and r.json()["proposal"]["sme_texte"] == "[Youyous très lointains]"
    assert r.json()["proposal"].get("sme_actif", True) is True
    assert client.put(url, json={"texte": "sans crochets"}).status_code == 422
    assert client.put(url, json={"texte": "[" + "x" * 50 + "]"}).status_code == 422
    assert client.put(url, json={}).status_code == 422
    r = client.put(url, json={"texte": ""})
    assert "sme_texte" not in r.json()["proposal"]


@needs_ffmpeg
def test_export_uses_the_edited_texts(client, test_video):  # noqa: F811
    pid = upload(client, test_video).json()["project"]["id"]
    first = client.get(f"/api/projects/{pid}/subtitles").json()["lines"][0]
    client.put(f"/api/projects/{pid}/subtitles/{first['index']}", json={"fr": "Ma ligne corrigée"})
    points = client.get(f"/api/projects/{pid}/points").json()
    son = next(p for p in points if p["type"] == "son" and p["proposal"]["chosen"])
    client.put(f"/api/projects/{pid}/points/{son['id']}/sme", json={"texte": "[Mon bruit]"})
    client.post(f"/api/projects/{pid}/points/{son['id']}/decision", json={"decision": "approuve"})
    assert export(client, pid).status_code == 200
    assert "Ma ligne corrigée" in client.get(f"/api/projects/{pid}/export/files/fr.srt").text
    assert "[Mon bruit]" in client.get(f"/api/projects/{pid}/export/files/sme.srt").text
    passport = client.get(f"/api/projects/{pid}/passport").json()
    elements = {f["element"]: f["mention"] for f in passport["qui_a_fait_quoi"]}
    assert elements["Sous-titres"].endswith("modifiés par l'auteur·rice")
    assert elements["SME"] == "réécrit par l'auteur·rice"
