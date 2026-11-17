"""sound_analysis: FAKE for this deliverable (fixed events). No points by itself."""

from __future__ import annotations

from asaru.core.schemas import Point
from asaru.modules.base import Context
from asaru.modules.fakes import fake_sound_events


class SoundAnalysisModule:
    name = "sound_analysis"
    requires = ["prepare"]

    def run(self, ctx: Context) -> list[Point]:
        events = fake_sound_events(ctx.duration)
        ctx.publish(self.name, {"simule": True, "events": [e.model_dump() for e in events]},
                    filename="sound_events.json")
        return []
