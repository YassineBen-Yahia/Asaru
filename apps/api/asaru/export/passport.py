"""Ethics passport: passport.json + passport.html (Jinja2)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import NamedTuple

from jinja2 import Environment, FileSystemLoader, select_autoescape

from asaru import __version__
from asaru.core.energy import passport_carbon_summary
from asaru.core.schemas import Decision, GlossaryEntry, LibrarySound, Point, Project, SubtitleLine, utcnow
from asaru.core.storage import write_json
from asaru.export.qr import qr_svg
from asaru.validation.links import PLACED
from asaru.validation.manual import was_moved
from asaru.validation.provenance import AI_MODULES, Provenance, fate
from asaru.validation.subtitles import was_retimed

TEMPLATES = Path(__file__).parent / "templates"
LICENCE_TYPE = "par projet, perpétuelle, non exclusive"
NOTE_ELEMENT = "Note culturelle"  # the registry never shows the detail of these rows (notes are never public)
PROPOSALS_ELEMENT = "Propositions de l'IA"  # what the AI proposed and what became of it (counts only)
SPOTTED_MENTION = "moment signalé par l'IA"  # the AI found the moment, whoever chose what went there
PROPOSALS_KIND = {"foley": "sons", "culture": "notes culturelles"}


class IssuedLicence(NamedTuple):
    """A licence of the project for one sound, as the passport shows it: an id and whether it was free.
    Never a price (spec 7.9)."""

    id: str
    gratuite: bool


class PublicInfo(NamedTuple):
    """Where the passport is published: the public id, the link (QR code target), the day the identity is public and
    whether it was sealed."""

    id: str
    lien: str
    publie_le: str  # the day the identity is public (the export day when it was not sealed)
    scelle: bool = False  # the film's identity was sealed at the time of this export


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
    public: PublicInfo | None = None,
    empreinte: dict | None = None,
    lines: list[SubtitleLine] | None = None,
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
            "sme": "écrit par le créateur du son" if rec.origine == "createur" else "rédigé par l'équipe",
            "usage": usage,
        } for rec, usage in sounds_used],
        "glossaire": [{"id": gid, "statut": glossary[gid].statut if gid in glossary else "inconnu",
                       "valide_par": glossary[gid].valide_par if gid in glossary else None}
                      for gid in glossary_used],
        "export": export_info,
        "empreinte": empreinte,
        "statut": "valide",
        "energie": passport_carbon_summary(project.energy.get("modules", [])),
        "public": public._asdict() if public else None,
        "qui_a_fait_quoi": _who_did_what(project, points, sounds_used, lines or [],
                                         Provenance(points, decisions, project.jobs)),
    }


def _fait(element: str, mention: str, detail: str, ia: bool) -> dict:
    return {"element": element, "mention": mention, "detail": detail, "ia": ia}


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _spotted_detail(point: Point, ai: Point, what: str, same_sound: bool = False) -> str:
    """Detail of a « moment signalé par l'IA » row: the element, and the AI proposal it replaces (none to name when
    the element is that proposal, rewritten)."""
    if ai.id == point.id:
        return what
    return f"{what} (proposition {ai.id} {fate(ai)}{', même son que proposé' if same_sound else ''})"


def _funnel_fact(module: str, f: dict) -> dict:
    parts = [_n(f["retenues"], "retenue telle quelle", "retenues telles quelles"),
             _n(f["reecrites"], "réécrite", "réécrites"), _n(f["rejetees"], "rejetée", "rejetées"),
             _n(f["sans_reponse"], "laissée sans réponse", "laissées sans réponse")]
    detail = f"{_n(f['proposees'], 'proposée', 'proposées')} : " + ", ".join(p for p in parts if not p.startswith("0 "))
    if f["ajoutees_a_la_main"]:
        detail += f" ; {_n(f['ajoutees_a_la_main'], 'ajoutée', 'ajoutées')} à la main"
        if f["dont_sur_moment_ia"]:
            detail += f" (dont {f['dont_sur_moment_ia']} sur un moment signalé par l'IA)"
    # The AI was used on this film whatever became of what it proposed; the per-element rows above say what remains.
    return _fait(PROPOSALS_ELEMENT, PROPOSALS_KIND[module], detail, True)


def _who_did_what(project: Project, points: list[Point], sounds_used: list[tuple[LibrarySound, str]],
                  lines: list[SubtitleLine], prov: Provenance) -> list[dict]:
    """What the AI did and what the human decided, per element of the film (spec 7.1). Only what is true:
    subtitles are never marked as reviewed (there is no « relu » mark); only the lines the user rewrote or added
    are counted (a deleted line leaves no trace). A sound or a note the author added by hand, or rewrote, on a moment
    the AI spotted says so (`Provenance`), and the AI's proposals are counted with what became of them."""
    facts: list[dict] = []
    if "subtitles" in project.modules_resolved:
        human = sum(1 for ln in lines if ln.nature == "humain")
        if human:
            facts.append(_fait("Sous-titres", "générés par IA, modifiés par l'auteur·rice",
                               f"{human} ligne(s) sur {len(lines)} réécrite(s) ou ajoutée(s) par l'auteur·rice", True))
        else:
            facts.append(_fait("Sous-titres", "générés par IA", "aucune relecture enregistrée", True))
        retimed = sum(1 for ln in lines if was_retimed(ln))
        if retimed:
            facts.append(_fait("Sous-titres", "horaires ajustés par l'auteur·rice",
                               f"{retimed} ligne(s) sur {len(lines)} déplacée(s) ou raccourcie(s) par l'auteur·rice",
                               False))
    elif lines:  # no subtitle analysis ran: every line was written by hand
        facts.append(_fait("Sous-titres", "écrits par l'auteur·rice", f"{len(lines)} ligne(s) écrite(s) à la main",
                           False))
    for p in points:
        if p.type.value == "sens" and p.status in PLACED:
            ia = p.nature == "ia"
            if p.source_module == "manuel":
                mention = "ajoutée par l'auteur·rice"
            else:
                mention = "brouillon IA, approuvé par l'auteur·rice" if ia else "réécrite par l'auteur·rice"
            what = f"{p.id} : « {p.proposal.get('term', '')} »"
            facts.append(_fait(NOTE_ELEMENT, mention, what, ia))
            ai = prov.spotted_by_ai(p)
            if ai:
                facts.append(_fait(NOTE_ELEMENT, SPOTTED_MENTION, _spotted_detail(p, ai, what), True))
            if was_moved(p):
                facts.append(_fait(NOTE_ELEMENT, "moment ajusté par l'auteur·rice", what, False))
    used = {rec.id: rec for rec, _ in sounds_used}
    placed = [(p, used[p.proposal.get("chosen")]) for p in points
              if p.type.value == "son" and p.status in PLACED and p.proposal.get("chosen") in used]
    for p, rec in placed:
        ia = p.nature == "ia"
        if p.source_module == "manuel":
            mention = "ajouté par l'auteur·rice"
        else:
            mention = "proposé par IA, choisi par l'auteur·rice" if ia else "choisi par l'auteur·rice hors proposition"
        facts.append(_fait("Son", mention, rec.titre, ia))
        ai = prov.spotted_by_ai(p)
        if ai:
            facts.append(_fait("Son", SPOTTED_MENTION,
                               _spotted_detail(p, ai, rec.titre, prov.same_sound_proposed(p, ai)), True))
        if was_moved(p):
            facts.append(_fait("Son", "moment ajusté par l'auteur·rice", rec.titre, False))
    for p, rec in placed:
        if p.proposal.get("sme_actif", True):
            if p.proposal.get("sme_texte"):
                facts.append(_fait("SME", "réécrit par l'auteur·rice", rec.titre, False))
            else:
                facts.append(_fait("SME", "écrits par le créateur du son" if rec.origine == "createur"
                                   else "rédigés par l'équipe", rec.titre, False))
    for module in AI_MODULES:
        funnel = prov.funnel(module)
        if funnel:
            facts.append(_funnel_fact(module, funnel))
    return facts


def _licence(lic: IssuedLicence | None) -> dict | None:
    return {"id": lic.id, "type": LICENCE_TYPE, "gratuite": lic.gratuite} if lic else None


def write_passport(passport: dict, out_dir: Path) -> tuple[Path, Path]:
    json_path = out_dir / "passport.json"
    write_json(json_path, passport)
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    qr = qr_svg(passport["public"]["lien"]) if passport.get("public") else None
    html = env.get_template("passport.html.j2").render(p=passport, STATUS_FR=STATUS_FR, qr=qr)
    html_path = out_dir / "passport.html"
    html_path.write_text(html, encoding="utf-8")
    return json_path, html_path
