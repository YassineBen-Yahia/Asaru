"""Scene-aware sound analysis. It produces events; foley turns missing events into proposals."""

from __future__ import annotations

from pydantic import BaseModel

from asaru.core.schemas import Point, SoundEvent
from asaru.modules.base import Context
from asaru.modules.fakes import fake_sound_events
from asaru.modules.sound.prompts import EVENTS_SYSTEM


class SoundEventsResult(BaseModel):
    events: list[SoundEvent]


class SoundAnalysisModule:
    name = "sound_analysis"
    requires = ["prepare"]

    def run(self, ctx: Context) -> list[Point]:
        if ctx.settings.fake_mode:
            events = fake_sound_events(ctx.duration)
            simulated = True
        else:
            frames = sorted(ctx.paths.keyframes.glob("*.jpg"))
            descriptions = ctx.vision.describe(frames)
            interval = ctx.settings.prepare.keyframe_interval_s
            payload = {"images": [
                {"start": round(index * interval, 3), "end": round(min((index + 1) * interval, ctx.duration), 3),
                 "description": description}
                for index, description in enumerate(descriptions)
            ]}
            result = ctx.llm.complete_json("sound_events", EVENTS_SYSTEM, payload, SoundEventsResult)
            events = [event.model_copy(update={
                "start": max(0.0, min(event.start, ctx.duration)),
                "end": max(0.0, min(event.end, ctx.duration)),
            }) for event in result.events if event.label.strip() and event.query.strip() and event.end > event.start]
            simulated = False
        ctx.publish(self.name, {"simule": simulated, "events": [e.model_dump() for e in events]},
                    filename="sound_events.json")
        return []
