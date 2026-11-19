"""Who spotted a moment: the passport tells the AI's part even when the author later replaced its content.

The AI does two things for a sound or a note: it spots a moment, then proposes what goes there. The author can
reject the proposal and add something by hand, or rewrite it. Without this module the passport would then say
« ajouté par l'auteur·rice » and count no AI at all, although the AI found the moment. Here a placed element is
tied to the AI's proposal it replaces, so the passport can say both (« moment signalé par l'IA » + who chose the
content). Pure functions, computed at export from the final state: dragging a sound onto a moment does not dodge it.

What this cannot see: an author who reads the AI's proposals and re-creates them somewhere else or from memory. The
passport says so, and counts what the AI proposed and what became of it (`funnel`) instead of guessing.
"""

from __future__ import annotations

from collections.abc import Iterable

from asaru.core.schemas import Decision, Job, Point, PointType, Status
from asaru.validation.manual import MANUAL_MODULE

# The modules whose points are the AI's proposals, and the kind of element each one proposes. The notes that come with
# a library sound (`regle_de_lien`) are not the AI's detection: they follow their sound.
AI_MODULES: dict[str, PointType] = {"foley": PointType.son, "culture": PointType.sens}

# An element is tied to an AI proposal when their ranges overlap by at least this share of the shorter one.
# Mirrored by `apps/web/lib/ai-moments.ts` (the editor warns before the add): change both together.
MIN_OVERLAP = 0.25

_FATE_FR = {Status.rejete: "rejetée", Status.a_valider: "laissée sans réponse", Status.reecrit: "réécrite",
            Status.approuve: "retenue"}


def is_ai_proposal(point: Point) -> bool:
    """A point the AI detected (an author's own point, or a note that follows a sound, is not)."""
    return AI_MODULES.get(point.source_module) == point.type


def ai_range(point: Point) -> tuple[float, float]:
    """The range the AI proposed (the author may have moved the point since)."""
    original = point.proposal.get("intervalle_ia")
    return (original[0], original[1]) if original else (point.start, point.end)


def overlap_ratio(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Overlap of two ranges as a share of the shorter one (0 when they do not overlap)."""
    inter = min(a[1], b[1]) - max(a[0], b[0])
    shortest = min(a[1] - a[0], b[1] - b[0])
    return inter / shortest if inter > 0 and shortest > 0 else 0.0


def fate(point: Point) -> str:
    """What became of an AI proposal, in French, for the passport."""
    return _FATE_FR[point.status]


class Provenance:
    """Ties the author's own elements, and the rewritten ones, to the AI proposals they replace."""

    def __init__(self, points: Iterable[Point], decisions: Iterable[Decision], jobs: Iterable[Job]):
        self.points = list(points)
        self._created: dict[str, str] = {}
        for d in decisions:  # a point's first decision is its creation when it was added by hand
            self._created.setdefault(d.point_id, d.at)
        self._finished = {j.module: j.finished_at for j in jobs if j.finished_at}

    def _existed_before(self, ai: Point, manual: Point) -> bool:
        """An AI proposal added by a late analysis, after the author had placed their own element, did not inspire it.
        With no timestamp to compare, the proposal is assumed to come first (the usual case)."""
        done, created = self._finished.get(ai.source_module), self._created.get(manual.id)
        return not (done and created and done > created)

    def spotted_by_ai(self, point: Point) -> Point | None:
        """The AI proposal that spotted the moment of a placed element, or None.
        - an AI proposal the author rewrote: itself (its content is no longer the AI's, its moment is);
        - an element the author added by hand: the AI proposal of the same kind it overlaps most, that existed before
          it, whatever became of it (rejected, left unanswered, kept, rewritten)."""
        if is_ai_proposal(point):
            return point if point.nature == "humain" else None
        if point.source_module != MANUAL_MODULE:
            return None
        best: tuple[float, Point] | None = None
        for ai in self.points:
            if ai.type != point.type or not is_ai_proposal(ai) or not self._existed_before(ai, point):
                continue
            ratio = overlap_ratio((point.start, point.end), ai_range(ai))
            if ratio >= MIN_OVERLAP and (best is None or ratio > best[0]):
                best = (ratio, ai)
        return best[1] if best else None

    def same_sound_proposed(self, point: Point, ai: Point) -> bool:
        """The author's sound is one the AI listed for this moment."""
        listed = list(ai.proposal.get("candidates") or [])
        listed += list((ai.proposal.get("proposition_ia") or {}).get("candidates") or [])
        ids = {c.get("library_id") if isinstance(c, dict) else getattr(c, "library_id", None) for c in listed}
        return point.proposal.get("chosen") in ids

    def funnel(self, module: str) -> dict | None:
        """What the AI proposed with `module` and what became of it; None when it proposed nothing."""
        kind = AI_MODULES[module]
        proposed = [p for p in self.points if p.source_module == module]
        if not proposed:
            return None
        by_hand = [p for p in self.points if p.source_module == MANUAL_MODULE and p.type == kind]
        return {
            "proposees": len(proposed),
            "retenues": sum(p.status == Status.approuve for p in proposed),
            "reecrites": sum(p.status == Status.reecrit for p in proposed),
            "rejetees": sum(p.status == Status.rejete for p in proposed),
            "sans_reponse": sum(p.status == Status.a_valider for p in proposed),
            "ajoutees_a_la_main": len(by_hand),
            "dont_sur_moment_ia": sum(self.spotted_by_ai(p) is not None for p in by_hand),
        }
