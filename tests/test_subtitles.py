import random

from asaru.core.config import SubtitlesCfg, load_settings
from asaru.core.schemas import Point, PointType, Status, SubtitleLine
from asaru.export.subtitles import (
    Cue,
    context_cues,
    fmt_ts,
    render_srt,
    render_vtt,
    sme_cues,
    to_ms,
)
from asaru.modules.culture.glossary import find_in_text, load_glossary
from asaru.modules.translation.module import LLMLine, normalize_lines


def line(i, start, end, fr="Bonjour"):
    return SubtitleLine(index=i, start=start, end=end, darija="مرحبا", fr=fr)


def sens(pid, start, end, note="Une note courte."):
    return Point(id=pid, project_id="t", type=PointType.sens, start=start, end=end, risk="r",
                 proposal={"glossary_id": None, "term": "x", "note_short": note,
                           "note_long": "long", "in_glossary": False},
                 nature="ia", validator_role="realisatrice", status=Status.approuve,
                 source_module="culture")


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


def test_context_cue_follows_line_and_is_cut_before_next_line():
    lines = [line(1, 0.0, 2.0), line(2, 4.0, 6.0)]
    cues, skipped = context_cues(lines, [sens("pp_001", 0.0, 2.0)], 20.0, 3.5, 1.0)
    ctx = [c for c in cues if "ℹ" in c.text]
    assert len(ctx) == 1 and skipped == []
    assert ctx[0].start_ms == 2000 and ctx[0].end_ms == 4000  # cut at next line
    assert ctx[0].text == "<i>ℹ Une note courte.</i>"


def test_context_cue_full_length_when_room():
    cues, _ = context_cues([line(1, 0.0, 2.0)], [sens("pp_001", 0.5, 1.5)], 20.0, 3.5, 1.0)
    ctx = [c for c in cues if "ℹ" in c.text][0]
    assert (ctx.start_ms, ctx.end_ms) == (2000, 5500)


def test_context_cue_skipped_when_gap_too_small():
    lines = [line(1, 0.0, 2.0), line(2, 2.5, 4.0)]
    cues, skipped = context_cues(lines, [sens("pp_001", 0.0, 2.0)], 20.0, 3.5, 1.0)
    assert not [c for c in cues if "ℹ" in c.text]
    assert skipped[0]["point_id"] == "pp_001"
    assert "espace insuffisant" in skipped[0]["raison"]


def test_context_cue_clamped_to_video_end():
    cues, _ = context_cues([line(1, 0.0, 2.0)], [sens("pp_001", 0, 2)], 4.0, 3.5, 1.0)
    assert [c for c in cues if "ℹ" in c.text][0].end_ms == 4000


def test_context_cues_never_overlap_dialogue_random():
    rng = random.Random(42)
    for _ in range(200):
        t, lines = 0.0, []
        for i in range(rng.randint(1, 8)):
            t += rng.uniform(0, 3)
            d = rng.uniform(1, 6)
            lines.append(line(i + 1, round(t, 3), round(t + d, 3)))
            t += d
        pts = [sens(f"pp_{k:03d}", s := rng.uniform(0, t), s + rng.uniform(0.2, 2))
               for k in range(rng.randint(1, 6))]
        cues, _ = context_cues(lines, pts, t + 2, 3.5, 1.0)
        dialog = [c for c in cues if "ℹ" not in c.text]
        notes = [c for c in cues if "ℹ" in c.text]
        for n in notes:
            assert n.end_ms - n.start_ms >= 1000
            for d in dialog:
                assert n.end_ms <= d.start_ms or n.start_ms >= d.end_ms, (n, d)
        for a, b in zip(notes, notes[1:]):
            assert a.end_ms <= b.start_ms


def test_sme_track_merges_dialogue_and_sounds():
    acces = Point(id="pp_009", project_id="t", type=PointType.acces, start=0.5, end=1.0, risk="r",
                  proposal={"text_fr": "[Youyous au loin]"}, nature="ia",
                  validator_role="relecteur_sme", status=Status.approuve, source_module="sme")
    cues = sme_cues([line(1, 0.0, 2.0)], [acces])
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
    assert ids == ["yaatik_essaha"]  # « صحة » not double-counted as saha
    ids = [m.entry.id for m in find_in_text("Inchallah on mange une brik", entries, 88)]
    assert set(ids) == {"inchallah", "brik"}
