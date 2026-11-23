"""Foley proposals grounded in real library sounds, found by meaning (or by shared words as a fallback)."""

from __future__ import annotations

from asaru.core.schemas import Point, PointType, SoundEvent
from asaru.modules.base import Context
from asaru.modules.foley.library import load_library, searchable
from asaru.modules.foley.search import keyword_search


class FoleyModule:
    name = "foley"
    requires = ["sound_analysis"]

    def run(self, ctx: Context) -> list[Point]:
        library = searchable(load_library(ctx.settings))
        gain = ctx.settings.export.foley_default_gain_db
        points = []
        for ev in (SoundEvent.model_validate(e) for e in ctx.outputs["sound_analysis"]["events"]):
            if ev.present_in_audio:
                continue
            search = ctx.sound_search
            candidates = (search.search(ev.query, library) if search
                          else keyword_search(ev.query, library, k=ctx.settings.sound_search.k))
            points.append(ctx.make_point(
                PointType.son, ev.start, ev.end,
                f"Son absent de la bande sonore ({ev.label.lower()}) : le public perd une partie "
                f"de l'atmosphère de la scène.",
                {"query": ev.query, "candidates": candidates,
                 "chosen": candidates[0]["library_id"] if candidates else None,
                 "gain_db": gain, "label": ev.label, "sme_actif": True,
                 "scene_description": ev.scene_description, "sme_texte": ev.sme_draft},
                source_module=self.name,
            ))
        return points
