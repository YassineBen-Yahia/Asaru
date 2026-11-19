"""Freesound acquisition keeps a playable preview without requiring FFmpeg."""

import importlib.util
from pathlib import Path


def _script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "fetch_freesound.py"
    spec = importlib.util.spec_from_file_location("fetch_freesound", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_preview_url_uses_the_hq_mp3_variant_for_a_library_file():
    sound = {"previews": {"preview-hq-mp3": "https://example.test/preview.mp3", "preview-hq-ogg": "https://example.test/preview.ogg"}}
    assert _script().preview_url(sound) == "https://example.test/preview.mp3"


def test_needs_acquisition_backfills_metadata_for_an_existing_uncredited_file(tmp_path):
    (tmp_path / "market.mp3").write_bytes(b"preview")
    record = {"id": "ambiance_marche_cc0", "fichier": "market.mp3", "source_url": None}
    assert _script().needs_acquisition(record, tmp_path) is True
