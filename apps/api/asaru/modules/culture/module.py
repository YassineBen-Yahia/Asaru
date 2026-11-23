"""culture: glossary fuzzy match + LLM notes, then LLM detection of other likely references.

Reads the transcript (darija), never the subtitles: the two modules are siblings that share only the transcription."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from asaru.core.parallel import run_parallel
from asaru.core.schemas import Point, PointType, TranscriptSegment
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
    segment_id: int | None = None
    context_id: str | None = None
    term: str
    note_short: str
    note_long: str
    evidence: str = ""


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
    requires = ["transcription", "sound_analysis"]

    def run(self, ctx: Context) -> list[Point]:
        cfg = ctx.settings.culture
        glossary = load_glossary(ctx.settings.resolve(ctx.settings.paths.glossary))
        if not glossary:
            ctx.logger.warning("Glossaire vide ou introuvable : seule la détection LLM sera utilisée.")
        segments = [TranscriptSegment.model_validate(d) for d in ctx.outputs["transcription"]["segments"]]
        observations = ctx.outputs.get("sound_analysis", {}).get("observations", [])

        # 1. Glossary matches (deterministic)
        items: list[dict[str, Any]] = []
        for seg in segments:
            for m in find_in_text(seg.text, glossary, cfg.fuzzy_threshold):
                items.append({"item_id": f"{m.entry.id}@{seg.id}", "segment": seg, "entry": m.entry,
                              "term": m.form, "score": m.score})
        # one point per (entry, segment)
        items = list({it["item_id"]: it for it in items}.values())

        # The two LLM calls (notes on the glossary matches, detection of other references) are independent:
        # with several machines they run at the same time. Points are made afterwards, in the same order.
        # Created once here (not by each parallel call), and only when there is something to ask.
        llm: Any = ctx.llm if items or segments or observations else None
        calls: dict[str, Callable[[], Any]] = {}
        if items:
            notes_payload = {"items": [{
                "item_id": it["item_id"], "terme": it["term"],
                "replique_darija": it["segment"].text,
                "glossaire": {"type": it["entry"].type, "note_courte": it["entry"].note_courte,
                              "note_longue": it["entry"].note_longue},
            } for it in items]}
            calls["notes"] = lambda: llm.complete_json("culture_notes",
                                                       NOTES_SYSTEM.format(max_short=cfg.note_short_max),
                                                       notes_payload, NotesResult)
        if segments or observations:
            detect_payload = {
                "repliques": [{"id": seg.id, "darija": seg.text} for seg in segments],
                "observations": observations,
                "deja_trouves": sorted({it["term"] for it in items}),
            }
            calls["detect"] = lambda: llm.complete_json("culture_detect",
                                                        DETECT_SYSTEM.format(max_short=cfg.note_short_max),
                                                        detect_payload, DetectResult)
        parallel = getattr(llm, "parallelism", 1)  # a client without machines (or a test double): one at a time
        results = dict(zip(calls, run_parallel(lambda call: call(), calls.values(), parallel), strict=True))

        notes: dict[str, Note] = {n.item_id: n for n in results["notes"].notes} if "notes" in results else {}

        points: list[Point] = []
        for it in items:
            entry, seg = it["entry"], it["segment"]
            note = notes.get(it["item_id"])
            points.append(ctx.make_point(
                PointType.sens, seg.start, seg.end,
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
        if "detect" in results:
            res = results["detect"]
            by_id = {seg.id: seg for seg in segments}
            by_context = {str(observation["id"]): observation for observation in observations}
            known = {normalize(f) for e in glossary for f in e.formes}
            seen: set[tuple[str, str]] = set()
            for ref in res.references:
                ref_seg = by_id.get(ref.segment_id) if ref.segment_id is not None else None
                observation = by_context.get(ref.context_id or "")
                source_id = str(ref.segment_id) if ref_seg is not None else str(ref.context_id or "")
                key = (source_id, normalize(ref.term))
                invalid_reference = (ref_seg is None and observation is None) or not ref.evidence
                if invalid_reference or key in seen or normalize(ref.term) in known:
                    continue
                seen.add(key)
                if ref_seg is not None:
                    start, end = ref_seg.start, ref_seg.end
                else:
                    assert observation is not None  # a reference with neither was skipped just above
                    start, end = float(observation["start"]), float(observation["end"])
                points.append(ctx.make_point(
                    PointType.sens, start, end, RISK_OUT_OF_GLOSSARY,
                    {"glossary_id": None, "term": ref.term,
                     "note_short": shorten(ref.note_short, cfg.note_short_max),
                     "note_long": ref.note_long, "in_glossary": False, "note_source": "llm",
                     "evidence": ref.evidence},
                    source_module=self.name,
                ))
        return points
