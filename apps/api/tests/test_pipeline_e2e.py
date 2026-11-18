import hashlib
import json
import subprocess
from pathlib import Path

from asaru.core.pipeline import run_pipeline
from asaru.core.schemas import PointType, Status
from asaru.export.kit import export_project, subtitle_streams
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library
from asaru.validation.links import approve_all, set_sme

from .conftest import needs_ffmpeg


def stream_md5(path: Path, selector: str) -> str:
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-map", selector,
                          "-c", "copy", "-f", "md5", "-"], capture_output=True, text=True, check=True)
    return out.stdout.strip()


def frame_md5(path: Path, at: float) -> str:
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                          "-f", "md5", "-"], capture_output=True, text=True, check=True)
    return out.stdout.strip()


def approve(settings, repo, pid):
    points = repo.load_points(pid)
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary))}
    decisions, _ = approve_all(points, load_library(settings), glossary)
    repo.save_points(pid, points)
    repo.append_decisions(pid, decisions)
    return points


@needs_ffmpeg
def test_full_pipeline_all_modules(settings, repo, test_video):
    project = run_pipeline(test_video, ["subtitles", "culture", "foley"], settings, repo,
                           project_id="e2e", echo=lambda *_: None)
    assert [j.status for j in project.jobs] == ["termine"] * 6
    paths = repo.paths("e2e")
    for f in ("video.mp4", "audio.wav", "transcript.json", "subtitles_fr.json", "sound_events.json"):
        assert (paths.root / f).exists(), f
    # Project and points live in the database, not in JSON files.
    assert not (paths.root / "project.json").exists() and not (paths.root / "points.json").exists()
    assert repo.load_points("e2e")
    assert list(paths.keyframes.glob("*.jpg"))

    points = repo.load_points("e2e")
    types = {p.type for p in points}
    assert types == {PointType.sens, PointType.son}  # language and access are never points
    assert any(not p.proposal["in_glossary"] and p.risk == "hors glossaire, à vérifier"
               for p in points if p.type == PointType.sens)

    n_points = len(points)
    points = approve(settings, repo, "e2e")
    assert len(points) == n_points + 1  # the youyous sound brought its cultural note
    assert all(p.status == Status.approuve for p in points)

    info = export_project("e2e", settings, repo)
    out = paths.export
    mp4 = out / info["video"]
    for f in ("fr.srt", "fr.vtt", "sme.srt", "sme.ttml", "fr_contexte.srt", "fr_contexte.ttml", "notes.json",
              "passport.json", "passport.html"):
        assert (out / f).exists(), f

    subs = subtitle_streams(mp4)
    assert [s["title"] for s in subs] == ["Français", "SME", "Français + contexte", "Français + SME + contexte"]
    # every track comes in the three formats, and the full one carries dialogue, SME and notes
    for stem in ("fr", "sme", "fr_contexte", "sme_contexte"):
        for ext in ("srt", "vtt", "ttml"):
            assert (out / f"{stem}.{ext}").is_file(), f"{stem}.{ext}"
    full = (out / "sme_contexte.srt").read_text(encoding="utf-8")
    assert "ℹ" in full and "[" in full  # a cultural note and the SME of a sound
    assert all(s["codec"] == "mov_text" and s["language"] == "fre" for s in subs)
    # the video stream is copied bit for bit, never re-encoded
    assert stream_md5(mp4, "0:v") == stream_md5(paths.video, "0:v")
    # foley sounds were mixed -> audio differs from the original
    assert stream_md5(mp4, "0:a") != stream_md5(paths.video, "0:a")
    assert "mixé" in info["audio"]

    # the viewing copy draws the subtitles into the picture (re-encoded: the stream-copied MP4 above stays the work)
    burned = out / info["video_incrustee"]
    assert burned.name.endswith("_asaru_incruste.mp4") and burned.name in info["fichiers"]
    assert not subtitle_streams(burned)
    assert stream_md5(burned, "0:a") == stream_md5(mp4, "0:a")  # the same mixed audio
    assert frame_md5(burned, 1.0) != frame_md5(paths.video, 1.0)  # text on the picture where a line is spoken
    assert not (out / "sme_incruste.srt").exists()

    passport = json.loads((out / "passport.json").read_text(encoding="utf-8"))
    assert passport["traitement"]["mode"].startswith("simulé")
    assert passport["validation_complete_par_approve_all"] is True
    assert {s["nature"] for s in passport["sons"]} == {"synthetique_test"}
    assert any("SYNTHÉTIQUE" in w for w in info["avertissements"])
    assert "Passeport éthique" in (out / "passport.html").read_text(encoding="utf-8")
    assert set(passport["traitement"]["temps_par_module_s"]) == set(project.modules_resolved)
    # the fingerprint covers every file of the kit but the passport, and matches the files on disk
    assert set(passport["empreinte"]["fichiers"]) == set(info["fichiers"]) - {"passport.json", "passport.html"}
    for name, digest in passport["empreinte"]["fichiers"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest, name

    srt = (out / "fr_contexte.srt").read_text(encoding="utf-8")
    assert "<i>ℹ " in srt
    # the SME layer carries the library SME of every placed sound
    sme = (out / "sme.srt").read_text(encoding="utf-8")
    assert "[Youyous au loin]" in sme and "[Brouhaha du souk]" in sme


@needs_ffmpeg
def test_unchecked_sme_is_left_out_of_the_accessibility_layer(settings, repo, test_video):
    run_pipeline(test_video, ["foley"], settings, repo, project_id="off", echo=lambda *_: None)
    points = approve(settings, repo, "off")
    youyous = next(p for p in points if p.type == PointType.son and p.proposal["chosen"] == "youyous")
    set_sme(points, youyous.id, False)
    repo.save_points("off", points)
    info = export_project("off", settings, repo)
    sme = (repo.paths("off").export / "sme.srt").read_text(encoding="utf-8")
    assert "[Youyous au loin]" not in sme and "[Brouhaha du souk]" in sme
    assert "mixé" in info["audio"]  # the sound itself is still placed


@needs_ffmpeg
def test_subtitles_culture_keeps_original_audio(settings, repo, test_video):
    project = run_pipeline(test_video, ["subtitles", "culture"], settings, repo,
                           project_id="sc", echo=lambda *_: None)
    assert not {"sound_analysis", "foley"} & set(project.modules_resolved)
    assert not (repo.paths("sc").root / "sound_events.json").exists()
    points = approve(settings, repo, "sc")
    assert not [p for p in points if p.type == PointType.son]
    info = export_project("sc", settings, repo)
    mp4 = repo.paths("sc").export / info["video"]
    assert "d'origine conservée" in info["audio"]
    assert stream_md5(mp4, "0:a") == stream_md5(repo.paths("sc").video, "0:a")
    assert [s["title"] for s in subtitle_streams(mp4)] == ["Français", "Français + contexte"]
    assert not (repo.paths("sc").export / "sme.srt").exists()


@needs_ffmpeg
def test_culture_alone_runs_without_subtitles(settings, repo, test_video):
    """Sens reads the transcript: no subtitle step, no subtitle file, notes anchored on the transcript segments."""
    project = run_pipeline(test_video, ["culture"], settings, repo, project_id="so", echo=lambda *_: None)
    assert project.modules_resolved == ["prepare", "transcription", "sound_analysis", "culture"]
    assert not repo.paths("so").subtitles.exists()
    points = approve(settings, repo, "so")
    sens = [p for p in points if p.type == PointType.sens]
    assert sens
    segments = repo.load_artifact("so", "transcript.json")["segments"]
    spans = {(s["start"], s["end"]) for s in segments}
    assert all((p.start, p.end) in spans for p in sens)
    info = export_project("so", settings, repo)
    mp4 = repo.paths("so").export / info["video"]
    assert [s["title"] for s in subtitle_streams(mp4)] == ["Contexte"]
    assert not (repo.paths("so").export / "fr.srt").exists()
