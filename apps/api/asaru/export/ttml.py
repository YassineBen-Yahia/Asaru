"""IMSC1 (W3C TTML profile) writer: the timed-text format streaming platforms, broadcasters and mastering workflows
exchange. Unlike SRT and WebVTT it carries placement and size in the file itself, through regions and styles, and
overlapping text is normal: the dialogue sits at the bottom, the SME just above it, the cultural notes small at the
top left, as in the editor.

Written with the standard library only. It is checked for well-formedness and structure by the tests; it has not been
validated against a reference IMSC processor.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from asaru.export.subtitles import Cue

PROFILE = "http://www.w3.org/ns/ttml/profile/imsc1.1/text"

# Font sizes are percentages of the TTML default (1 cell = 1/15 of the picture height): 80 % is about 5.5 % of the
# height, like the burned-in copy; 55 % is the smaller size of the notes.
_REGIONS = {
    "dialogue": ('tts:origin="10% 72%" tts:extent="80% 24%" tts:displayAlign="after" tts:textAlign="center"',
                 'tts:fontSize="80%" tts:color="white" tts:textOutline="black 0.05c"'),
    "sme": ('tts:origin="10% 62%" tts:extent="80% 9%" tts:displayAlign="after" tts:textAlign="center"',
            'tts:fontSize="80%" tts:color="white" tts:textOutline="black 0.05c"'),
    "notes": ('tts:origin="2% 3%" tts:extent="60% 20%" tts:displayAlign="before" tts:textAlign="start"',
              'tts:fontSize="55%" tts:color="white" tts:textOutline="black 0.05c"'),
}


def _clock(ms: int) -> str:
    h, rem = divmod(max(0, ms), 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _text(text: str) -> str:
    """Cue text as TTML content: escaped, line breaks as <br/>, the <i> of the cues as an italic span."""
    body = escape(text).replace("&lt;i&gt;", '<span tts:fontStyle="italic">').replace("&lt;/i&gt;", "</span>")
    return body.replace("\n", "<br/>")


def render_ttml(regions: dict[str, list[Cue]], lang: str = "fr") -> str:
    """`regions` maps a region name (`dialogue`, `sme`, `notes`) to its cues; only the regions given are declared."""
    unknown = set(regions) - set(_REGIONS)
    if unknown:
        raise ValueError(f"Région TTML inconnue : {sorted(unknown)}")
    used = [name for name in _REGIONS if name in regions]
    head = "".join(f'<region xml:id="{n}" {_REGIONS[n][0]}/>' for n in used)
    styles = "".join(f'<style xml:id="{n}" {_REGIONS[n][1]}/>' for n in used)
    timed = sorted(((c.start_ms, n, i, c) for n in used for i, c in enumerate(regions[n], 1)),
                   key=lambda t: (t[0], t[1], t[2]))
    paragraphs = [
        f'<p xml:id="{n}{i}" begin="{_clock(c.start_ms)}" end="{_clock(c.end_ms)}" region="{n}" style="{n}">'
        f"{_text(c.text)}</p>"
        for _, n, i, c in timed
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<tt xml:lang="{lang}" xmlns="http://www.w3.org/ns/ttml" xmlns:tts="http://www.w3.org/ns/ttml#styling" '
        'xmlns:ttp="http://www.w3.org/ns/ttml#parameter" ttp:timeBase="media" '
        f'ttp:contentProfiles="{PROFILE}">\n'
        f'  <head>\n    <styling>{styles}</styling>\n    <layout>{head}</layout>\n  </head>\n'
        '  <body>\n    <div>\n      ' + "\n      ".join(paragraphs) + "\n    </div>\n  </body>\n</tt>\n"
    )


def write_ttml(regions: dict[str, list[Cue]], path: Path, lang: str = "fr") -> Path:
    path.write_text(render_ttml(regions, lang), encoding="utf-8")
    return path
