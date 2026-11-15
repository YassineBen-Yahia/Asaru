"""sme: `acces` points for sounds heard in the original soundtrack.
Sounds added by foley get their SME text through the link rules (validation/links.py)."""

from __future__ import annotations

from asaru.core.schemas import Point, PointType, SoundEvent
from asaru.modules.base import Context


class SmeModule:
    name = "sme"
    requires = ["sound_analysis"]

    def run(self, ctx: Context) -> list[Point]:
        points = []
        for ev in (SoundEvent.model_validate(e) for e in ctx.outputs["sound_analysis"]["events"]):
            if not ev.present_in_audio:
                continue
            points.append(ctx.make_point(
                PointType.acces, ev.start, ev.end,
                f"Information sonore inaccessible aux spectateurs sourds ou malentendants : "
                f"{ev.label.lower()}.",
                {"text_fr": f"[{ev.label}]"},
                source_module=self.name,
            ))
        return points
