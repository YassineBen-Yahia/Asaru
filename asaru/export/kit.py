"""Export orchestrator: mixed audio, SRT/VTT, MP4 with soft subtitle tracks, notes, passport."""

from __future__ import annotations

import time

from asaru.core import media
from asaru.core.config import Settings
from asaru.core.schemas import PointType, Status, SubtitleLine
from asaru.core.storage import ProjectRepository, write_json
from asaru.export.mixdown import SoundPlacement, mix
from asaru.export.mux import mux
from asaru.export.passport import build_passport, write_passport
from asaru.export.subtitles import context_cues, line_cues, sme_cues, write_srt, write_vtt
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library, sound_path
from asaru.modules.translation.module import wrap_fr

KEPT = (Status.approuve, Status.reecrit)


def export_project(project_id: str, settings: Settings, repo: ProjectRepository, echo=print) -> dict:
    t0 = time.perf_counter()
    project = repo.load_project(project_id)
    points = repo.load_points(project_id)
    decisions = repo.load_decisions(project_id)
    paths = repo.paths(project_id)
    out = paths.export
    out.mkdir(parents=True, exist_ok=True)
    library = load_library(settings)
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary))}
    warnings: list[str] = []
    kept = [p for p in points if p.status in KEPT]
    pending = [p for p in points if p.status == Status.a_valider]
    if pending:
        warnings.append(f"{len(pending)} point(s) encore à valider : ignorés dans l'export.")

    # --- dialogue lines (+ human rewrites of `langue` points) ----------------------------
    data = repo.load_artifact(project_id, "subtitles_fr.json")
    lines = [SubtitleLine.model_validate(d) for d in data["lines"]] if data else []
    for p in kept:
        if p.type == PointType.langue and p.status == Status.reecrit:
            hit = [ln for ln in lines if ln.start < p.end and ln.end > p.start]
            if len(hit) == 1:
                hit[0].fr = "\n".join(wrap_fr(p.proposal["fr"], settings.subtitles.max_chars_per_line)[:2])
            else:
                warnings.append(f"{p.id} : réécriture non reportée ({len(hit)} lignes concernées).")

    # --- audio ---------------------------------------------------------------------------
    audio = None
    sounds_used = []
    son_points = [p for p in kept if p.type == PointType.son]
    if "foley" not in project.modules_resolved:
        audio_desc = "bande sonore d'origine conservée (module foley non sélectionné)"
    else:
        placements = []
        for p in son_points:
            rec = library.get(p.proposal.get("chosen") or "")
            if rec is None:
                warnings.append(f"{p.id} : aucun son choisi, ignoré.")
                continue
            f = sound_path(rec, settings)
            if not f.exists():
                warnings.append(f"{p.id} : fichier manquant {f.name} ({rec.id}), son non mixé.")
                continue
            if rec.nature != "reel":
                warnings.append(f"{rec.id} : son SYNTHÉTIQUE de test, à ne jamais diffuser.")
            placements.append(SoundPlacement(f, p.start, p.end,
                                             float(p.proposal.get("gain_db", -6.0))))
            sounds_used.append((rec, f"{p.id} à {p.start:.2f} s"))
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
    acces = [p for p in kept if p.type == PointType.acces]
    if acces:
        tracks.append((write_srt(sme_cues(lines, acces), out / "sme.srt"), "SME"))
        write_vtt(sme_cues(lines, acces), out / "sme.vtt")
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
    project.export_duration_s = export_info["duree_s"]
    project.status = "exporte"
    passport = build_passport(project, points, decisions, sounds_used, glossary, export_info)
    write_passport(passport, out)
    export_info["fichiers"] += ["passport.json", "passport.html"]
    repo.save_project(project)
    return export_info


def subtitle_streams(mp4) -> list[dict]:
    """[{codec, title, language}] for each subtitle stream (used by tests and the CLI)."""
    info = media.probe(mp4)
    return [{"codec": s.get("codec_name"), "title": s.get("tags", {}).get("title")
             or s.get("tags", {}).get("handler_name"),
             "language": s.get("tags", {}).get("language")}
            for s in info["streams"] if s.get("codec_type") == "subtitle"]
