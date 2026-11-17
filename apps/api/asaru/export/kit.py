"""Export orchestrator: mixed audio, SRT/VTT, MP4 with soft subtitle tracks, notes, passport."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from asaru.billing.export import placed_sounds
from asaru.core import media
from asaru.core.config import Settings
from asaru.core.schemas import PointType, Status, SubtitleLine
from asaru.core.storage import ProjectRepository, write_json
from asaru.export.fingerprint import kit_fingerprint
from asaru.export.mixdown import SoundPlacement, mix
from asaru.export.mux import mux
from asaru.export.passport import IssuedLicence, PublicInfo, build_passport, write_passport
from asaru.export.subtitles import context_cues, line_cues, sme_cues, write_srt, write_vtt
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library, sound_path
from asaru.validation.links import PLACED

KEPT = PLACED  # the same statuses decide what is mixed (here) and what is charged (billing.export.placed_sounds)
STAGING = "export.tmp"
SET_ASIDE = "export.old"


def staging_dir(repo: ProjectRepository, project_id: str) -> Path:
    """The folder a kit is built in before it replaces `export/`; a leftover of a crash is removed first."""
    path = repo.paths(project_id).root / STAGING
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():
        raise OSError(f"Impossible de vider le dossier temporaire d'export : {path}")
    return path


def export_project(project_id: str, settings: Settings, repo: ProjectRepository, echo=print) -> dict:
    """Builds and publishes the kit without billing (pipeline tests); the API bills (asaru/api/routes.py)."""
    built = staging_dir(repo, project_id)
    old = None
    try:
        info = build_kit(project_id, settings, repo, built, licences={}, cineaste=None)
        old = set_aside_kit(repo, project_id)
    except BaseException:
        restore_kit(repo, project_id, old)
        shutil.rmtree(built, ignore_errors=True)
        raise
    publish_kit(project_id, repo, built, info)
    return info


def set_aside_kit(repo: ProjectRepository, project_id: str) -> Path | None:
    """Moves the current `export/` to `export.old`, so that publishing is a rename onto a free name.

    This is the step that fails when a file of the kit is held open (download in progress, sync lock on
    Windows): the API runs it before charging, so such a failure costs nothing. None if there was no kit."""
    paths = repo.paths(project_id)
    old = paths.root / SET_ASIDE
    shutil.rmtree(old, ignore_errors=True)  # leftover of a crash
    if old.exists():
        raise OSError(f"Impossible de vider l'ancien kit mis de côté : {old}")
    if not paths.export.exists():
        return None
    paths.export.rename(old)
    return old


def restore_kit(repo: ProjectRepository, project_id: str, old: Path | None) -> None:
    """Puts the kit set aside back in place (the export was abandoned before being charged)."""
    export = repo.paths(project_id).export
    if old is not None and old.exists() and not export.exists():
        old.rename(export)


def publish_kit(project_id: str, repo: ProjectRepository, built: Path, info: dict) -> None:
    """Moves the kit just built to `export/` (set aside first, see `set_aside_kit`), marks the project exported,
    then deletes the previous kit: no file of it survives."""
    paths = repo.paths(project_id)
    built.rename(paths.export)
    project = repo.load_project(project_id)
    project.export_duration_s = info["duree_s"]
    project.status = "exporte"
    repo.save_project(project)
    shutil.rmtree(paths.root / SET_ASIDE, ignore_errors=True)


def build_kit(project_id: str, settings: Settings, repo: ProjectRepository, out_dir: Path,
              licences: dict[str, IssuedLicence], cineaste: str | None, public: PublicInfo | None = None) -> dict:
    """Writes the whole kit into `out_dir` (passport included) without touching the project's status.

    `public` (the registry entry of the export) is None for exports outside the registry: no link, no QR."""
    t0 = time.perf_counter()
    project = repo.load_project(project_id)
    points = repo.load_points(project_id)
    decisions = repo.load_decisions(project_id)
    paths = repo.paths(project_id)
    out = out_dir
    out.mkdir(parents=True, exist_ok=True)
    library = load_library(settings)
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary))}
    warnings: list[str] = []
    kept = [p for p in points if p.status in KEPT]
    pending = [p for p in points if p.status == Status.a_valider]
    if pending:
        warnings.append(f"{len(pending)} point(s) encore à valider : ignorés dans l'export.")

    # --- dialogue lines --------------------------------------------------------------------
    data = repo.load_artifact(project_id, "subtitles_fr.json")
    lines = [SubtitleLine.model_validate(d) for d in data["lines"]] if data else []

    # --- audio ---------------------------------------------------------------------------
    audio = None
    sounds_used = []
    sme_layer: list[tuple[float, float, str]] = []  # SME of the sounds actually placed
    son_points = [p for p in kept if p.type == PointType.son]
    if "foley" not in project.modules_resolved:
        audio_desc = "bande sonore d'origine conservée (module foley non sélectionné)"
    else:
        placements = []
        mixable = {rec.id for rec in placed_sounds(project, points, library, settings)}  # = what is charged
        for p in son_points:
            rec = library.get(p.proposal.get("chosen") or "")
            if rec is None:
                warnings.append(f"{p.id} : aucun son choisi, ignoré.")
                continue
            f = sound_path(rec, settings)
            if rec.id not in mixable:
                warnings.append(f"{p.id} : fichier manquant {f.name} ({rec.id}), son non mixé.")
                continue
            if rec.nature != "reel":
                warnings.append(f"{rec.id} : son SYNTHÉTIQUE de test, à ne jamais diffuser.")
            placements.append(SoundPlacement(f, p.start, p.end,
                                             float(p.proposal.get("gain_db", -6.0))))
            sounds_used.append((rec, f"{p.id} à {p.start:.2f} s"))
            if p.proposal.get("sme_actif", True):
                sme_layer.append((p.start, p.end, rec.sme_fr))
        if placements:
            audio = mix(paths.video, placements, paths.work / "mix.m4a", project.duration_s or 0)
            audio_desc = f"bande d'origine + {len(placements)} son(s) mixé(s) au niveau d'origine"
        else:
            audio_desc = "bande sonore d'origine conservée (aucun son approuvé disponible)"

    # --- subtitle files ------------------------------------------------------------------
    tracks: list[tuple] = []
    files: list[str] = []
    if lines:
        write_vtt(line_cues(lines), out / "fr.vtt")
        tracks.append((write_srt(line_cues(lines), out / "fr.srt"), "Français"))
        files += ["fr.srt", "fr.vtt"]
    if sme_layer:
        tracks.append((write_srt(sme_cues(lines, sme_layer), out / "sme.srt"), "SME"))
        write_vtt(sme_cues(lines, sme_layer), out / "sme.vtt")
        files += ["sme.srt", "sme.vtt"]
    sens = [p for p in kept if p.type == PointType.sens]
    skipped: list[dict] = []
    if sens:
        cues, skipped = context_cues(lines, sens, project.duration_s or 0,
                                     settings.export.context_cue_duration_s,
                                     settings.export.context_cue_min_gap_s)
        tracks.append((write_srt(cues, out / "fr_contexte.srt"), "Français + contexte"))
        write_vtt(cues, out / "fr_contexte.vtt")
        files += ["fr_contexte.srt", "fr_contexte.vtt"]
        for s in skipped:
            warnings.append(f"{s['point_id']} : {s['raison']}.")

    # --- MP4 -----------------------------------------------------------------------------
    video_out = out / f"{project_id}_asaru.mp4"
    mux(paths.video, video_out, tracks, audio=audio)
    files.append(video_out.name)

    # --- notes.json + passport -----------------------------------------------------------
    write_json(out / "notes.json", {
        "avertissement": "Notes proposées par l'IA ou issues du glossaire (brouillon) ; "
                         "seul le statut indique une validation humaine.",
        "notes": [{"point_id": p.id, "debut": p.start, "fin": p.end, "terme": p.proposal["term"],
                   "note_courte": p.proposal["note_short"], "note_longue": p.proposal["note_long"],
                   "dans_glossaire": p.proposal["in_glossary"], "statut": p.status.value,
                   "nature": p.nature}
                  for p in sens],
        "notes_non_affichees": skipped,
    })
    files.append("notes.json")

    export_info = {
        "video": video_out.name, "audio": audio_desc, "pistes": [t for _, t in tracks],
        "fichiers": files, "avertissements": warnings,
        "duree_s": round(time.perf_counter() - t0, 3),
    }
    empreinte = kit_fingerprint(out, files)  # every file but the passport, which carries the fingerprint
    passport = build_passport(project, points, decisions, sounds_used, glossary, export_info, licences, cineaste,
                              public=public, empreinte=empreinte)
    write_passport(passport, out)
    export_info["fichiers"] += ["passport.json", "passport.html"]
    return export_info


def subtitle_streams(mp4) -> list[dict]:
    """[{codec, title, language}] for each subtitle stream (used by tests and the CLI)."""
    info = media.probe(mp4)
    return [{"codec": s.get("codec_name"), "title": s.get("tags", {}).get("title")
             or s.get("tags", {}).get("handler_name"),
             "language": s.get("tags", {}).get("language")}
            for s in info["streams"] if s.get("codec_type") == "subtitle"]
