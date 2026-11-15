"""culture: glossary fuzzy match + LLM notes, then LLM detection of other likely references."""

from __future__ import annotations

from pydantic import BaseModel

from asaru.core.schemas import Point, PointType, SubtitleLine
from asaru.modules.base import Context
from asaru.modules.culture.glossary import find_in_text, load_glossary, normalize
from asaru.modules.culture.prompts import DETECT_SYSTEM, NOTES_SYSTEM

RISK_OUT_OF_GLOSSARY = "hors glossaire, à vérifier"


class Note(BaseModel):
    item_id: str
    note_short: str
    note_long: str


class NotesResult(BaseModel):
    notes: list[Note]


class Reference(BaseModel):
    line_index: int
    term: str
    note_short: str
    note_long: str


class DetectResult(BaseModel):
    references: list[Reference]


def shorten(text: str, max_len: int) -> str:
    text = " ".join(text.split())
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


class CultureModule:
    name = "culture"
    requires = ["subtitles"]

    def run(self, ctx: Context) -> list[Point]:
        cfg = ctx.settings.culture
        glossary = load_glossary(ctx.settings.resolve(ctx.settings.paths.glossary))
        if not glossary:
            ctx.logger.warning("Glossaire vide ou introuvable : seule la détection LLM sera utilisée.")
        lines = [SubtitleLine.model_validate(d) for d in ctx.outputs["subtitles"]["lines"]]

        # 1. Glossary matches (deterministic)
        items = []
        for ln in lines:
            for m in find_in_text(f"{ln.darija} {ln.fr}", glossary, cfg.fuzzy_threshold):
                items.append({"item_id": f"{m.entry.id}@{ln.index}", "line": ln, "entry": m.entry,
                              "term": m.form, "score": m.score})
        # one point per (entry, line)
        items = list({it["item_id"]: it for it in items}.values())

        notes: dict[str, Note] = {}
        if items:
            payload = {"items": [{
                "item_id": it["item_id"], "terme": it["term"],
                "ligne_darija": it["line"].darija, "ligne_fr": it["line"].fr,
                "glossaire": {"type": it["entry"].type, "note_courte": it["entry"].note_courte,
                              "note_longue": it["entry"].note_longue},
            } for it in items]}
            res = ctx.llm.complete_json("culture_notes",
                                        NOTES_SYSTEM.format(max_short=cfg.note_short_max),
                                        payload, NotesResult)
            notes = {n.item_id: n for n in res.notes}

        points: list[Point] = []
        for it in items:
            entry, ln = it["entry"], it["line"]
            note = notes.get(it["item_id"])
            points.append(ctx.make_point(
                PointType.sens, ln.start, ln.end,
                f"Référence culturelle « {it['term']} » : sans contexte, le public étranger "
                f"risque de perdre le sens de la réplique.",
                {
                    "glossary_id": entry.id,
                    "term": it["term"],
                    "note_short": shorten(note.note_short if note else entry.note_courte,
                                          cfg.note_short_max),
                    "note_long": note.note_long if note else entry.note_longue,
                    "in_glossary": True,
                    "note_source": "llm_ancree_glossaire" if note else "glossaire",
                    "glossary_statut": entry.statut,
                    "match_score": round(it["score"], 1),
                },
                source_module=self.name,
            ))

        # 2. Other likely references proposed by the LLM (never presented as validated)
        if lines:
            payload = {
                "lignes": [{"index": ln.index, "darija": ln.darija, "fr": ln.fr} for ln in lines],
                "deja_trouves": sorted({it["term"] for it in items}),
            }
            res = ctx.llm.complete_json("culture_detect",
                                        DETECT_SYSTEM.format(max_short=cfg.note_short_max),
                                        payload, DetectResult)
            by_index = {ln.index: ln for ln in lines}
            known = {normalize(f) for e in glossary for f in e.formes}
            seen: set[tuple[int, str]] = set()
            for ref in res.references:
                ln = by_index.get(ref.line_index)
                key = (ref.line_index, normalize(ref.term))
                if ln is None or key in seen or normalize(ref.term) in known:
                    continue
                seen.add(key)
                points.append(ctx.make_point(
                    PointType.sens, ln.start, ln.end, RISK_OUT_OF_GLOSSARY,
                    {"glossary_id": None, "term": ref.term,
                     "note_short": shorten(ref.note_short, cfg.note_short_max),
                     "note_long": ref.note_long, "in_glossary": False, "note_source": "llm"},
                    source_module=self.name,
                ))
        return points
