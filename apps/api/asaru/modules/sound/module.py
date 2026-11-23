"""Scene-aware sound analysis. It produces events; foley turns missing events into proposals.

Each keyframe gets a free description from the vision model and, when the `vision-local` extra is installed, the
visual concepts SigLIP2 confirms locally (core/concepts.py): the two work together, the tags never replace the
description. Both, with the audio evidence, go to the LLM and into the observations `culture` reads.
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor

from pydantic import BaseModel

from asaru.core.schemas import Point, SoundEvent
from asaru.modules.base import Context
from asaru.modules.fakes import fake_sound_events
from asaru.modules.sound.prompts import EVENTS_CONCEPTS, EVENTS_SYSTEM


class SoundEventsResult(BaseModel):
    events: list[SoundEvent]


MARKET_CUES = ("souk", "marché", "marche", "étal", "boutique", "commerce")
ACTIVITY_CUES = ("passant", "piéton", "foule", "personne")
STREET_CUES = ("rue", "route", "avenue", "boulevard", "ruelle")
VEHICLE_CUES = ("voiture", "véhicule", "taxi", "bus", "moto", "scooter")
CROWD_AUDIO_CUES = ("crowd", "crowd noise", "speech babble", "brouhaha", "market")
TRAFFIC_AUDIO_CUES = ("traffic", "vehicle", "car", "engine", "motor")


def concept_tags(tagging: Future | None, count: int, logger) -> list[list[dict]]:
    """The tags of each keyframe, or empty lists: a tagger failure never stops the analysis."""
    if tagging is None:
        return [[] for _ in range(count)]
    try:
        tags = tagging.result()
    except Exception as exc:  # noqa: BLE001 - optional evidence; the vision description still runs
        logger.warning("Concepts visuels ignorés pour cette analyse : %s", exc)
        return [[] for _ in range(count)]
    return tags if len(tags) == count else [[] for _ in range(count)]


def keyframe_windows(times: list[float], duration: float, window_s: float) -> list[dict]:
    """Short detailed analysis windows centred at the frames retained after scene selection."""
    return [
        {"start": round(max(0.0, timestamp), 3), "end": round(min(timestamp + window_s, duration), 3)}
        for timestamp in times
        if timestamp < duration
    ]


def market_foley_fallback(
    descriptions: list[str], windows: list[dict], audio_evidence: list[list[dict]],
    visual_cues: list[str] | None = None,
) -> list[SoundEvent]:
    """Add conservative visual fallback proposals when the LLM found no sound event.

    `visual_cues` (one text per keyframe, e.g. the description plus its concept tags) is what the rules read;
    the `scene_description` shown to the user stays the vision model's description.
    """
    cues = visual_cues if visual_cues is not None else descriptions
    rules = (
        ("traffic", "Circulation urbaine", "rue circulation voitures", "[Circulation urbaine]"),
        ("market", "Brouhaha de marché", "souk ambiance foule", "[Brouhaha de marché]"),
        ("street", "Ambiance de rue", "rue ambiance passants", "[Bruit de la rue]"),
    )
    matches: dict[str, list[tuple[str, dict]]] = {rule[0]: [] for rule in rules}
    for description, cue, window, evidence in zip(descriptions, cues, windows, audio_evidence, strict=True):
        visual = cue.lower()
        heard = " ".join(str(item.get("label", "")).lower() for item in evidence)
        is_traffic = (
            any(cue in visual for cue in STREET_CUES)
            and any(cue in visual for cue in VEHICLE_CUES)
            and not any(cue in heard for cue in TRAFFIC_AUDIO_CUES)
        )
        is_market = (
            any(cue in visual for cue in MARKET_CUES)
            and any(cue in visual for cue in ACTIVITY_CUES)
            and not any(cue in heard for cue in CROWD_AUDIO_CUES)
        )
        is_street = (
            any(cue in visual for cue in STREET_CUES)
            and any(cue in visual for cue in ACTIVITY_CUES)
            and not any(cue in heard for cue in (*CROWD_AUDIO_CUES, *TRAFFIC_AUDIO_CUES))
        )
        rule_id = "traffic" if is_traffic else "market" if is_market else "street" if is_street else None
        if rule_id:
            matches[rule_id].append((description, window))
    events = []
    for rule_id, label, query, sme_draft in rules:
        if not matches[rule_id]:
            continue
        first_description, first_window = matches[rule_id][0]
        events.append(SoundEvent(
            start=float(first_window["start"]),
            end=float(matches[rule_id][-1][1]["end"]),
            label=label,
            query=query,
            present_in_audio=False,
            scene_description=first_description,
            sme_draft=sme_draft,
        ))
    return events


class SoundAnalysisModule:
    name = "sound_analysis"
    requires = ["prepare"]

    def run(self, ctx: Context) -> list[Point]:
        if ctx.settings.fake_mode:
            events = fake_sound_events(ctx.duration)
            simulated = True
        else:
            prepared = ctx.outputs.get("prepare", {})
            names = prepared.get("keyframes", [])
            frames = (
                [ctx.paths.keyframes / name for name in names]
                if names else sorted(ctx.paths.keyframes.glob("*.jpg"))
            )
            # The tags run on this PC's processor while the vision model works (cloud or Ollama machines).
            tagger = ctx.concepts
            with ThreadPoolExecutor(max_workers=1) as pool:
                tagging = pool.submit(tagger.tag, frames) if tagger and frames else None
                descriptions = ctx.vision.describe(frames)
                tags = concept_tags(tagging, len(descriptions), ctx.logger)
            times = prepared.get("keyframe_times_s", [])
            if len(times) != len(descriptions):
                interval = ctx.settings.prepare.keyframe_interval_s
                times = [index * interval for index in range(len(descriptions))]
            windows = keyframe_windows(times, ctx.duration, ctx.settings.prepare.detail_window_s)
            recognizer = ctx.audio
            audio_evidence = recognizer.analyze(ctx.paths.audio, windows) if recognizer else [[] for _ in windows]
            payload = {"images": [
                {**window, "description": description, "audio_evidence": evidence,
                 **({"visual_concepts": [tag["libelle"] for tag in frame_tags]} if tagger else {})}
                for window, description, evidence, frame_tags
                in zip(windows, descriptions, audio_evidence, tags, strict=True)
            ]}
            system = EVENTS_SYSTEM + EVENTS_CONCEPTS if tagger else EVENTS_SYSTEM
            result = ctx.llm.complete_json("sound_events", system, payload, SoundEventsResult)
            events = [event.model_copy(update={
                "start": max(0.0, min(event.start, ctx.duration)),
                "end": max(0.0, min(event.end, ctx.duration)),
            }) for event in result.events if event.label.strip() and event.query.strip() and event.end > event.start]
            if not events:
                # A confirmed tag (e.g. « souk (marché traditionnel) ») counts as a visual cue for the rules too.
                seen = [" ".join([description, *(tag["libelle"] for tag in frame_tags)])
                        for description, frame_tags in zip(descriptions, tags, strict=True)]
                events = market_foley_fallback(descriptions, windows, audio_evidence, visual_cues=seen)
            simulated = False
        observations = [
            {
                "id": f"scene_{index:03d}",
                **window,
                "scene_description": description,
                "audio_evidence": evidence,
                **({"visual_concepts": frame_tags} if tagger else {}),
            }
            for index, (window, description, evidence, frame_tags) in enumerate(
                zip(windows, descriptions, audio_evidence, tags, strict=True), start=1
            )
        ] if not ctx.settings.fake_mode else []
        ctx.publish(self.name, {
            "simule": simulated,
            "events": [e.model_dump() for e in events],
            "observations": observations,
            "result": "suggestions" if events else "none_grounded",
        },
                    filename="sound_events.json")
        return []
