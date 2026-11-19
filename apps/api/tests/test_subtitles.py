from xml.etree import ElementTree as ET

from asaru.core.config import SubtitlesCfg, load_settings
from asaru.core.schemas import Point, PointType, Status, SubtitleLine
from asaru.export.subtitles import (
    Cue,
    context_cues,
    fmt_ts,
    line_cues,
    note_cues,
    render_srt,
    render_vtt,
    sme_cues,
    to_ms,
)
from asaru.export.ttml import PROFILE, render_ttml
from asaru.modules.culture.glossary import find_in_text, load_glossary, normalize
from asaru.modules.translation.module import LLMLine, glossary_hints, normalize_lines


def line(i, start, end, fr="Bonjour"):
    return SubtitleLine(index=i, start=start, end=end, darija="مرحبا", fr=fr)


def sens(pid, start, end, note="Une note courte."):
    return Point(id=pid, project_id="t", type=PointType.sens, start=start, end=end, risk="r",
                 proposal={"glossary_id": None, "term": "x", "note_short": note,
                           "note_long": "long", "in_glossary": False},
                 nature="ia", status=Status.approuve, source_module="culture")


def test_timestamps():
    assert fmt_ts(to_ms(3723.456), ",") == "01:02:03,456"
    assert fmt_ts(to_ms(0.0005), ".") == "00:00:00.001"
    assert fmt_ts(to_ms(59.9999), ",") == "00:01:00,000"


def test_srt_and_vtt_format():
    cues = [Cue(0, 1500, "Ligne un\nLigne deux"), Cue(2000, 3000, "Trois")]
    srt = render_srt(cues)
    assert srt == ("1\n00:00:00,000 --> 00:00:01,500\nLigne un\nLigne deux\n\n"
                   "2\n00:00:02,000 --> 00:00:03,000\nTrois\n")
    vtt = render_vtt(cues)
    assert vtt.startswith("WEBVTT\n\n00:00:00.000 --> 00:00:01.500\n")
    assert "-->" in vtt and "," not in vtt.split("\n")[2]


def test_note_is_simultaneous_with_its_line_in_the_srt_cue():
    lines = [line(1, 0.0, 6.0), line(2, 6.0, 8.0)]
    cues, skipped = context_cues(lines, [sens("pp_001", 0.0, 6.0)])
    assert skipped == [] and [(c.start_ms, c.end_ms) for c in cues] == [(0, 6000), (6000, 8000)]
    assert cues[0].text == "Bonjour\n<i>ℹ Une note courte.</i>"  # same cue: no player shows it later
    assert cues[1].text == "Bonjour"


def test_note_takes_the_interval_of_its_line_not_of_the_point():
    cues, _ = context_cues([line(1, 2.0, 5.0)], [sens("pp_001", 3.0, 3.5)])
    assert [(c.start_ms, c.end_ms) for c in cues] == [(2000, 5000)]


def test_vtt_note_is_its_own_cue_at_the_top_left_with_the_same_times():
    notes, _ = note_cues([line(1, 0.0, 6.0)], [sens("pp_001", 0.0, 6.0)])
    assert [(c.start_ms, c.end_ms) for c in notes] == [(0, 6000)]
    vtt = render_vtt(line_cues([line(1, 0.0, 6.0)]) + notes)
    assert "00:00:00.000 --> 00:00:06.000 line:0 position:2% align:start size:60%\n<i>ℹ Une note courte.</i>" in vtt
    assert "00:00:00.000 --> 00:00:06.000\nBonjour" in vtt  # the dialogue cue carries no settings


def test_sound_note_outside_any_line_keeps_its_own_interval():
    cues, _ = context_cues([line(1, 0.0, 2.0)], [sens("pp_001", 10.0, 12.0)])
    assert [(c.start_ms, c.end_ms, c.text) for c in cues] == [(0, 2000, "Bonjour"),
                                                              (10000, 12000, "<i>ℹ Une note courte.</i>")]


def test_at_most_two_notes_per_line_the_rest_is_reported():
    pts = [sens(f"pp_{k}", 0.0, 2.0, note=f"Note {k}") for k in range(3)]
    cues, skipped = context_cues([line(1, 0.0, 2.0)], pts)
    assert cues[0].text.count("ℹ") == 2
    assert [s["point_id"] for s in skipped] == ["pp_2"]


def test_sme_track_merges_dialogue_and_sounds():
    cues = sme_cues([line(1, 0.0, 2.0)], [(0.5, 1.0, "[Youyous au loin]")])
    assert [c.text for c in cues] == ["Bonjour", "[Youyous au loin]"]


def test_normalize_lines_respects_limits():
    cfg = SubtitlesCfg()
    long_fr = "Ceci est une très longue réplique qui ne tient pas du tout dans deux lignes " \
              "de quarante-deux caractères, il faut donc la couper en plusieurs sous-titres."
    raw = [LLMLine(segment_id=1, start=0.0, end=0.4, darija="x", fr="Court"),
           LLMLine(segment_id=2, start=1.0, end=12.0, darija="y", fr=long_fr)]
    out = normalize_lines(raw, cfg, 20.0)
    for ln in out:
        rows = ln.fr.split("\n")
        assert len(rows) <= 2 and all(len(r) <= 42 for r in rows)
        assert ln.end - ln.start <= cfg.max_duration_s + 1e-6
    for a, b in zip(out, out[1:]):
        assert a.end <= b.start
    assert out[0].end - out[0].start >= 0.6 - 1e-6  # extended but stops at next line (1.0)
    assert len(out) >= 3


def test_normalize_lines_marks_subtitles_from_medium_confidence_as_needing_review():
    raw = [LLMLine(segment_id=1, start=0.0, end=2.0, darija="x", fr="A verifier")]

    out = normalize_lines(raw, SubtitlesCfg(), 2.0, confidence_by_segment={1: "medium"})

    assert out[0].verification_required is True


def test_glossary_hints_give_translator_the_cultural_meaning(settings):
    hints = glossary_hints(
        [{"id": 7, "text": "ya3tik essaha, khouya"}],
        settings,
    )

    assert hints == {
        7: [{
            "id": "yaatik_essaha",
            "forme": "ya3tik essaha",
            "type": "expression",
            "sens_fr": "« Que Dieu te donne la santé » : merci pour l'effort fourni.",
        }]
    }


def test_glossary_notes_are_short_and_drafts():
    s = load_settings()
    entries = load_glossary(s.resolve(s.paths.glossary))
    assert len(entries) >= 10
    for e in entries:
        assert len(e.note_courte) <= 80, e.id
        assert e.statut == "brouillon" and e.valide_par is None


def test_glossary_match_prefers_longest_expression():
    s = load_settings()
    entries = load_glossary(s.resolve(s.paths.glossary))
    ids = [m.entry.id for m in find_in_text("يعطيك الصحة يا خويا", entries, 88)]
    assert "yaatik_essaha" in ids  # « صحة » not double-counted as saha or bsaha
    assert not {"saha", "bsaha"} & set(ids)
    assert "ya_khoya" in ids  # « يا خويا » est aussi une entrée à part entière de la nouvelle base
    ids = [m.entry.id for m in find_in_text("Inchallah on mange une brik", entries, 88)]
    assert set(ids) == {"inchallah", "brik"}


def test_glossary_normalizes_digit_transliteration_and_curated_proverbs():
    s = load_settings()
    entries = load_glossary(s.resolve(s.paths.glossary))
    assert normalize("Ya3tik essaha") == normalize("Yatik essaha")
    ids = [m.entry.id for m in find_in_text("elli estahaw metou", entries, 88)]
    assert "tp042_elli_estahaw_metou" in ids
    assert len(entries) >= 45  # 10 project entries + 35 curated entries with a non-Scribd source


TT = "{http://www.w3.org/ns/ttml}"
TTS = "{http://www.w3.org/ns/ttml#styling}"
TTP = "{http://www.w3.org/ns/ttml#parameter}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def test_ttml_is_well_formed_imsc_with_a_small_top_left_notes_region():
    lines = [line(1, 0.0, 6.0, fr="Merci & <bravo>")]
    notes, _ = note_cues(lines, [sens("pp_001", 0.0, 6.0, note="Une note & une autre.")])
    root = ET.fromstring(render_ttml({"dialogue": line_cues(lines), "notes": notes}))
    assert root.tag == TT + "tt" and root.get(TTP + "contentProfiles") == PROFILE
    regions = {r.get(XML_ID): r for r in root.iter(TT + "region")}
    assert set(regions) == {"dialogue", "notes"}  # only the regions in use are declared
    assert regions["notes"].get(TTS + "origin") == "2% 3%" and regions["notes"].get(TTS + "textAlign") == "start"
    assert regions["dialogue"].get(TTS + "displayAlign") == "after"
    styles = {st.get(XML_ID): st for st in root.iter(TT + "style")}
    size = {k: int(v.get(TTS + "fontSize").rstrip("%")) for k, v in styles.items()}
    assert size["notes"] < size["dialogue"]  # the note is smaller than the dialogue
    paragraphs = {p.get(XML_ID): p for p in root.iter(TT + "p")}
    assert {(p.get("begin"), p.get("end"), p.get("region")) for p in paragraphs.values()} == {
        ("00:00:00.000", "00:00:06.000", "dialogue"), ("00:00:00.000", "00:00:06.000", "notes")}  # simultaneous
    for p in paragraphs.values():
        assert p.get("region") in regions and p.get("style") in styles
    assert "".join(paragraphs["dialogue1"].itertext()) == "Merci & <bravo>"  # escaped, then read back as it was
    italic = [sp for sp in paragraphs["notes1"].iter(TT + "span") if sp.get(TTS + "fontStyle") == "italic"]
    assert italic and "Une note & une autre." in "".join(paragraphs["notes1"].itertext())


def test_ttml_line_breaks_and_unknown_region():
    root = ET.fromstring(render_ttml({"dialogue": [Cue(0, 1000, "Ligne un\nLigne deux")]}))
    (p,) = root.iter(TT + "p")
    assert len(list(p.iter(TT + "br"))) == 1
    try:
        render_ttml({"autre": []})
    except ValueError:
        pass
    else:
        raise AssertionError("une région inconnue doit être refusée")
