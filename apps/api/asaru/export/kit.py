"""Export orchestrator: mixed audio, SRT/VTT, MP4 with soft subtitle tracks, notes, passport."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from asaru.billing.export import placed_sounds
from asaru.core import media
from asaru.core.config import Settings
from asaru.core.energy import GpuEnergyTracker
from asaru.core.media import MediaError
from asaru.core.schemas import PointType, Status, SubtitleLine
from asaru.core.storage import ProjectRepository, write_json
from asaru.export.fingerprint import kit_fingerprint
from asaru.export.mixdown import SoundPlacement, mix
from asaru.export.mux import burn_in, mux
from asaru.export.passport import IssuedLicence, PublicInfo, build_passport, write_passport
from asaru.export.subtitles import Cue, context_cues, line_cues, note_cues, sme_cues, to_ms, write_srt, write_vtt
from asaru.export.ttml import write_ttml
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library, sound_path
from asaru.validation.links import PLACED, sme_text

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
    """Builds and publishes the kit without billing (pipeline tests); the API bills (asaru/api/export_routes.py)."""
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
    if record := info.get("_energy_record"):
        project.energy["modules"] = [*project.energy.get("modules", []), record]
    project.status = "exporte"
    repo.save_project(project)
    shutil.rmtree(paths.root / SET_ASIDE, ignore_errors=True)


def build_kit(project_id: str, settings: Settings, repo: ProjectRepository, out_dir: Path,
              licences: dict[str, IssuedLicence], cineaste: str | None, public: PublicInfo | None = None) -> dict:
    """Measure export computation while the kit is built, then record it in the passport."""
    tracker = GpuEnergyTracker()
    tracker.start()
    try:
        return _build_kit(project_id, settings, repo, out_dir, licences, cineaste, public, tracker)
    finally:
        tracker.stop()


def _build_kit(project_id: str, settings: Settings, repo: ProjectRepository, out_dir: Path,
               licences: dict[str, IssuedLicence], cineaste: str | None, public: PublicInfo | None,
               export_tracker: GpuEnergyTracker) -> dict:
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
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary), tout=True)}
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
            sme_layer.append((p.start, p.end, sme_text(p, rec)))
    if placements:
        audio = mix(paths.video, placements, paths.work / "mix.m4a", project.duration_s or 0)
        audio_desc = f"bande d'origine + {len(placements)} son(s) mixé(s) au niveau d'origine"
    else:
        audio_desc = "bande sonore d'origine conservée (aucun son placé)"

    # --- subtitle files: every track in the three formats (SRT, WebVTT, IMSC1 TTML) -------------------
    tracks: list[tuple] = []
    files: list[str] = []
    skipped: list[dict] = []
    dialogue = line_cues(lines)
    sme_sounds = [Cue(to_ms(a), to_ms(b), text) for a, b, text in sme_layer]  # the SME of the sounds placed
    sens = [p for p in kept if p.type == PointType.sens]
    notes: list[Cue] = []  # each cultural note, at the same time as its line (WebVTT / TTML place it top left)
    merged: list[Cue] = []  # dialogue with its notes in the same cue (SRT / MP4 cannot overlap cues portably)
    if sens:
        merged, skipped = context_cues(lines, sens)
        notes, _ = note_cues(lines, sens)
        for sk in skipped:
            warnings.append(f"{sk['point_id']} : {sk['raison']}.")

    def by_time(cues: list[Cue]) -> list[Cue]:
        return sorted(cues, key=lambda c: (c.start_ms, c.end_ms))

    # (file name, soft track title in the MP4, SRT cues, WebVTT cues, IMSC regions)
    wanted = []
    if lines:
        wanted.append(("fr", "Français", dialogue, dialogue, {"dialogue": dialogue}))
    if sme_layer:
        wanted.append(("sme", "SME", sme_cues(lines, sme_layer), sme_cues(lines, sme_layer),
                       {"dialogue": dialogue, "sme": sme_sounds}))
    if sens:
        # Sens does not need the subtitles: without them the track holds the notes alone.
        wanted.append(("fr_contexte", "Français + contexte" if lines else "Contexte", merged,
                       by_time(dialogue + notes), {"dialogue": dialogue, "notes": notes}))
    if sme_layer and sens:
        wanted.append(("sme_contexte", "Français + SME + contexte" if lines else "SME + contexte",
                       by_time(merged + sme_sounds), by_time(dialogue + sme_sounds + notes),
                       {"dialogue": dialogue, "sme": sme_sounds, "notes": notes}))
    for stem, title, srt_cues, vtt_cues, regions in wanted:
        tracks.append((write_srt(srt_cues, out / f"{stem}.srt"), title))
        write_vtt(vtt_cues, out / f"{stem}.vtt")
        write_ttml(regions, out / f"{stem}.ttml")
        files += [f"{stem}.srt", f"{stem}.vtt", f"{stem}.ttml"]

    # --- MP4 -----------------------------------------------------------------------------
    video_out = out / f"{project_id}_asaru.mp4"
    mux(paths.video, video_out, tracks, audio=audio)
    files.append(video_out.name)
    # Soft tracks are not drawn by every player (browsers, Windows' own player): the viewing copy always shows them.
    burned_out = None
    dialogue_screen, notes_screen = out / "dialogue_incruste.srt", out / "notes_incruste.srt"
    try:
        # Dialogue with the SME of the sounds placed stacked on it; the notes apart, small at the top left.
        bottom = write_srt(sme_cues(lines, sme_layer), dialogue_screen) if lines or sme_layer else None
        top = write_srt(notes, notes_screen) if notes else None
        if bottom is not None or top is not None:
            burned_out = out / f"{project_id}_asaru_incruste.mp4"
            burn_in(paths.video, burned_out, bottom, top, audio=audio)
            files.append(burned_out.name)
    except MediaError as exc:
        burned_out = None
        warnings.append(f"Copie de visionnage avec sous-titres incrustés non produite : {str(exc)[:300]}")
    finally:
        dialogue_screen.unlink(missing_ok=True)
        notes_screen.unlink(missing_ok=True)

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

    export_info: dict[str, Any] = {
        "video": video_out.name, "video_incrustee": burned_out.name if burned_out else None,
        "audio": audio_desc, "pistes": [t for _, t in tracks],
        "fichiers": files, "avertissements": warnings,
        "duree_s": round(time.perf_counter() - t0, 3),
    }
    empreinte = kit_fingerprint(out, files)  # every file but the passport, which carries the fingerprint
    export_energy = {"module": "export", "duration_s": export_info["duree_s"], **export_tracker.stop()}
    passport_project = project.model_copy(deep=True)
    passport_project.energy["modules"] = [*passport_project.energy.get("modules", []), export_energy]
    passport = build_passport(passport_project, points, decisions, sounds_used, glossary, export_info, licences,
                              cineaste,
                              public=public, empreinte=empreinte, lines=lines)
    write_passport(passport, out)
    export_info["fichiers"] += ["passport.json", "passport.html"]
    return {**export_info, "_energy_record": export_energy}


def subtitle_streams(mp4) -> list[dict]:
    """[{codec, title, language}] for each subtitle stream (used by tests and the CLI)."""
    info = media.probe(mp4)
    return [{"codec": s.get("codec_name"), "title": s.get("tags", {}).get("title")
             or s.get("tags", {}).get("handler_name"),
             "language": s.get("tags", {}).get("language")}
            for s in info["streams"] if s.get("codec_type") == "subtitle"]
