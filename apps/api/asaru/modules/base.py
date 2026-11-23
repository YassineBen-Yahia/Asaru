"""Module protocol and the Context handed to every module.

Modules never touch the CLI or storage directly: they return points and publish
artifacts through the Context; the pipeline persists both.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from asaru.core.config import Settings
from asaru.core.schemas import Point, PointType, Project, validate_proposal
from asaru.core.storage import ProjectPaths


@runtime_checkable
class Module(Protocol):
    name: str
    requires: list[str]

    def run(self, ctx: Context) -> list[Point]: ...


@dataclass
class Context:
    project: Project
    paths: ProjectPaths
    settings: Settings
    logger: logging.Logger
    llm_factory: Callable[[], Any]
    asr_factory: Callable[[], Any]
    vision_factory: Callable[[], Any] = lambda: None
    audio_factory: Callable[[], Any] = lambda: None
    # Optional local models (vision-local extra); a factory returning None means « not used »: no concept tags,
    # and Foley falls back to the keyword search.
    concepts_factory: Callable[[], Any] = lambda: None
    sound_search_factory: Callable[[], Any] = lambda: None
    outputs: dict[str, Any] = field(default_factory=dict)  # module name -> output
    points: list[Point] = field(default_factory=list)  # points produced so far (read-only use)
    artifacts: dict[str, Any] = field(default_factory=dict)  # filename -> JSON data to persist
    next_id: int = 1
    _llm: Any = None
    _asr: Any = None
    _vision: Any = None
    _audio: Any = None
    _concepts: Any = field(default=None, repr=False)
    _sound_search: Any = field(default=None, repr=False)
    _resolved: set = field(default_factory=set, repr=False)

    # Clients are created lazily: a run without ASR/LLM modules never needs an API key.
    @property
    def llm(self):
        if self._llm is None:
            self._llm = self.llm_factory()
        return self._llm

    @property
    def asr(self):
        if self._asr is None:
            self._asr = self.asr_factory()
        return self._asr

    @property
    def vision(self):
        if self._vision is None:
            self._vision = self.vision_factory()
        return self._vision

    @property
    def audio(self):
        if self._audio is None:
            self._audio = self.audio_factory()
        return self._audio

    # These two may legitimately be None: resolve the factory once, not at every access.
    @property
    def concepts(self):
        if "concepts" not in self._resolved:
            self._concepts = self.concepts_factory()
            self._resolved.add("concepts")
        return self._concepts

    @property
    def sound_search(self):
        if "sound_search" not in self._resolved:
            self._sound_search = self.sound_search_factory()
            self._resolved.add("sound_search")
        return self._sound_search

    @property
    def duration(self) -> float:
        return float(self.project.duration_s or 0.0)

    def publish(self, module: str, data: Any, filename: str | None = None) -> None:
        self.outputs[module] = data
        if filename:
            self.artifacts[filename] = data

    def new_point_id(self) -> str:
        pid = f"pp_{self.next_id:03d}"
        self.next_id += 1
        return pid

    def make_point(
        self,
        type: PointType,
        start: float,
        end: float,
        risk: str,
        proposal: dict,
        source_module: str,
        nature: str = "ia",
        linked_to: list[str] | None = None,
    ) -> Point:
        validate_proposal(type, proposal)
        return Point(
            id=self.new_point_id(),
            project_id=self.project.id,
            type=type,
            start=round(start, 3),
            end=round(end, 3),
            risk=risk,
            proposal=proposal,
            nature=nature,
            linked_to=linked_to or [],
            source_module=source_module,
        )
