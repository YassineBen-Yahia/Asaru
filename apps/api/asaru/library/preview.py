"""Tagged previews: what a listener hears before placing a sound (a short beep over the recording).

The clean file never leaves through `/audio`; it is only served to its creator (`/fichier`) and mixed at export.
"""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

from asaru.core import media
from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound
from asaru.modules.foley.library import sound_path

# 1 kHz beep, 0.25 s every 3 s, quiet enough not to hide the sound but impossible to miss.
_BEEP = r"aevalsrc=0.35*sin(2*PI*1000*t)*lt(mod(t\,3)\,0.25):s=44100"
_FILTER = f"{_BEEP}[tag];[0:a]aresample=44100[src];[src][tag]amix=inputs=2:duration=first:normalize=0"


def tagged_preview(rec: LibrarySound, settings: Settings) -> Path:
    """The cached tagged preview of a sound, generated on first use. Raises FileNotFoundError without a source."""
    source = sound_path(rec, settings)
    if not source.is_file():
        raise FileNotFoundError(source)
    stat = source.stat()
    folder = settings.resolve(settings.paths.library_uploads) / "apercus"
    out = folder / f"{rec.id}-{stat.st_mtime_ns}-{stat.st_size}.m4a"
    if out.exists():
        return out
    folder.mkdir(parents=True, exist_ok=True)
    # Written beside the final name then renamed, so a concurrent reader never sees a half-written file.
    tmp = folder / f".tmp-{uuid.uuid4().hex}.m4a"
    try:
        media.ffmpeg("-i", str(source), "-filter_complex", _FILTER, "-c:a", "aac", "-b:a", "128k", str(tmp))
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    own = re.compile(rf"{re.escape(rec.id)}-\d+-\d+\.m4a")
    for old in folder.iterdir():
        if old != out and own.fullmatch(old.name):
            try:
                old.unlink(missing_ok=True)
            except OSError:
                pass  # Windows: a client is still streaming this older preview; it is harmless and removed next time
    return out
