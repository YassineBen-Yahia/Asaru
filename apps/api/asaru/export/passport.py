"""Ethics passport: passport.json + passport.html (Jinja2)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import NamedTuple

from jinja2 import Environment, FileSystemLoader, select_autoescape

from asaru import __version__
from asaru.core.schemas import Decision, GlossaryEntry, LibrarySound, Point, Project, utcnow
from asaru.core.storage import write_json
from asaru.library.store import consent_label

TEMPLATES = Path(__file__).parent / "templates"
LICENCE_TYPE = "par projet, perpétuelle, non exclusive"


class IssuedLicence(NamedTuple):
    """A licence of the project for one sound, as the passport shows it: an id and whether it was free.
    Never a price (spec 7.9)."""

    id: str
    gratuite: bool

STATUS_FR = {"a_valider": "à valider", "approuve": "approuvé", "reecrit": "réécrit",
             "rejete": "rejeté"}


def processing_mode(project: Project) -> str:
    providers = project.providers_used
    if any(p["provider"] == "fake" for p in providers):
        return "simulé (fournisseurs factices, aucun modèle appelé)"
    if any(p.get("cloud") for p in providers):
        return "cloud"
    return "local"


def build_passport(
    project: Project,
    points: list[Point],
    decisions: list[Decision],
    sounds_used: list[tuple[LibrarySound, str]],
    glossary: dict[str, GlossaryEntry],
    export_info: dict,
    licences: dict[str, IssuedLicence],
    cineaste: str | None,
) -> dict:
    """`licences` maps a sound id to its licence in this project (none when exported without billing)."""
    last_decision = {d.point_id: d for d in decisions}
    glossary_used = sorted({p.proposal.get("glossary_id") for p in points
                            if p.type.value == "sens" and p.proposal.get("glossary_id")})
    return {
        "asaru_version": __version__,
        "genere_le": utcnow(),
        "projet": {"id": project.id, "titre": project.title,
                   "video_source": Path(project.source_video).name,
                   "droits_declares_le": project.rights_declared_at,
                   "duree_s": project.duration_s, "cree_le": project.created_at, "cineaste": cineaste},
        "modules": {
            "selectionnes": project.modules_selected,
            "executes": project.modules_resolved,
            "ajoutes_automatiquement": [a.model_dump() for a in project.modules_added],
        },
        "traitement": {
            "mode": processing_mode(project),
            "cloud_autorise": project.cloud_allowed,
            "modeles": project.providers_used,
            "temps_par_module_s": {j.module: j.duration_s for j in project.jobs},
            "temps_export_s": export_info.get("duree_s"),
        },
        "points": {
            "total": len(points),
            "par_type": dict(Counter(p.type.value for p in points)),
            "par_statut": dict(Counter(p.status.value for p in points)),
            "detail": [{
                "id": p.id, "type": p.type.value, "debut": p.start, "fin": p.end,
                "nature": p.nature, "statut": p.status.value,
                "valide_via": last_decision[p.id].mode if p.id in last_decision else None,
                "module": p.source_module, "lie_a": p.linked_to,
            } for p in points],
        },
        "validation_complete_par_approve_all": any(d.mode == "approve_all" for d in decisions),
        "sons": [{
            "id": rec.id, "titre": rec.titre, "nature": rec.nature, "origine": rec.origine,
            "auteur": rec.auteur,
            "licence": _licence(licences.get(rec.id)),
            **({"licence_origine": rec.licence} if rec.origine == "equipe" else {}),
            "source_url": rec.source_url, "lieu": rec.lieu,
            "voix_identifiables": rec.voix_identifiables,
            "consentement_entrainement": consent_label(rec),
            "sme": "écrit par le créateur du son" if rec.origine == "createur" else "rédigé par l'équipe",
            "usage": usage,
        } for rec, usage in sounds_used],
        "glossaire": [{"id": gid, "statut": glossary[gid].statut if gid in glossary else "inconnu",
                       "valide_par": glossary[gid].valide_par if gid in glossary else None}
                      for gid in glossary_used],
        "export": export_info,
    }


def _licence(lic: IssuedLicence | None) -> dict | None:
    return {"id": lic.id, "type": LICENCE_TYPE, "gratuite": lic.gratuite} if lic else None


def write_passport(passport: dict, out_dir: Path) -> tuple[Path, Path]:
    json_path = out_dir / "passport.json"
    write_json(json_path, passport)
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    html = env.get_template("passport.html.j2").render(p=passport, STATUS_FR=STATUS_FR)
    html_path = out_dir / "passport.html"
    html_path.write_text(html, encoding="utf-8")
    return json_path, html_path
