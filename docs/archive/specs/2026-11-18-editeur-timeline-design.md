# Video editor timeline: design

Date: 2026-11-18. Size: a project (editor UI rework + backend rules + audio engine). Status: approved and implemented (see « As built » at the end).
Language: this doc is in English; every UI string, error message and passport wording it names is French, as in the rest of the repo.

## Intent and why

The editor works for a 30-second clip and falls short of what people expect from a video editor. The timeline always squeezes the whole film into one strip (no zoom, no scroll), only the sounds the user added by hand can be moved, subtitle times can't be edited at all, and the sounds the user places are never heard in the editor. The user wants the editor to follow the conventions of Premiere, DaVinci Resolve and CapCut: zoom and scroll, drag a clip's edges to extend or shorten it, drag it to move it, add and remove clips, hear the placed sounds while the film plays, and handle long films without lag. Asaru's rule stays: the AI proposes, a human decides, the passport says who did what, the film itself is never modified.

## Goals

1. **Zoomable, scrollable timeline** that stays fast on a 2-hour film (3,000 subtitles, hundreds of points): zoom around the cursor, horizontal scroll, fit-to-film, an overview bar, playhead follow during playback.
2. **Every clip is editable in time**: subtitles, AI sounds, manual sounds, unlinked cultural notes. Drag the body to move, drag an edge to trim, with snapping, live preview and one commit on release.
3. **Add and remove from the timeline**: a subtitle (double-click an empty spot, or the « + » of its lane), a sound (existing drag and « + »), delete with the `Suppr` key or the context menu.
4. **Placed sounds play with the film** in the editor, with the same trim, fade and gain as the export (what you hear is what the kit contains, except tagged previews of unlicensed paying sounds).
5. **Waveforms**: on sound clips (client-side), and a film-audio lane to place sounds against the real track.
6. **Undo and redo** (`Ctrl+Z`, `Ctrl+Shift+Z`) for the timeline edits.
7. Honest passport: timing changes by the author are recorded and worded as such.

## Non-goals

- Split/razor, ripple delete, multi-selection, copy/paste, drag a sound from the library onto a lane, speed control, touch pinch-zoom, several video tracks.
- Adding cultural notes by hand (notes still come from the AI or from a placed sound).
- Re-encoding or any change to the film. Sounds stay mixed into the audio at export, not separate tracks.
- Undo for everything: only moves, trims, adds and deletes done from the timeline (decisions, SME and text edits made in the inspector keep their own flow).
- Real-time collaboration, subtitle auto-timing against the audio.

## Anti-goals (a failure even if it works)

- The clock re-rendering the whole workspace every frame (today's design): long films must not stutter.
- A clip that jumps back while the request is in flight, or an edit lost silently when the API refuses it.
- Editor audio drifting audibly from the picture, or a sound heard in the editor that the export would not contain.
- Passport or UI copy claiming more than the backend does: no "relu", no "separate tracks", no "mixed preview" for sounds the user has no licence for (they play as the tagged preview, labelled).
- A subtitle turned into « ajouté par l'auteur·rice » just because an undo restored it.

## Constraints from the code

- `useVideoClock` (`hooks/use-video-clock.ts`) puts `time` in React state updated by rAF; `workspace.tsx` reads `clock.time`, so every frame re-renders stage, timeline, lists and inspector. `PassageTimeline` (253 lines) maps time to percent of the container; `SubtitlesList` renders all rows.
- API: `PUT /points/{id}/intervalle` (`routes.py` ~l.631) and `DELETE /points/{id}` only accept `source_module == "manuel"` points (`validation/manual.py::_manual_point`). `PUT /subtitles/{index}` takes `{fr}` only; `validation/subtitles.py` states times are not editable.
- Linked notes (`Point.linked_to`, `proposal.sound_id`) are simultaneous with their sound and already follow a manual move.
- `export/mixdown.py` is the audio truth: each sound starts from its beginning at `start`, is trimmed to `end - start` (min 0.1 s), faded out over `min(0.3, length/3)`, gain `gain_db`, no looping; the original track keeps its level (`normalize=0`).
- `GET /api/library/{id}/audio?projet=<id>` serves the clean file when the project holds the licence (or the sound is free/own), a tagged preview otherwise; it supports Range. `GET /projects/{id}/video` is a `FileResponse` (Range).
- Changing the `Point` contract needs team agreement (README). Extra keys in `proposal` are kept, so `proposal.intervalle_ia` is not a contract change. `SubtitleLine` gains optional fields (`start_ia`, `end_ia`, default `None`), which old `subtitles_fr.json` files load without.
- Next.js 16 (`apps/web/AGENTS.md`): everything here is client components; no new Next API is needed. No new npm dependency is planned.

## Approaches considered

**A. Custom DOM timeline on the current stack. Chosen.** Pixels-per-second scale, native horizontal scroll container, only visible clips rendered, pointer-event drags, Web Audio for sounds. No dependency; keeps tokens, hotkeys, queries and French a11y labels; the cost is writing drag, snap and zoom logic (kept in pure, tested modules).

**B. Canvas-drawn timeline.** Fastest at extreme length, but keyboard access, screen readers and French tooltips are hard, and nothing existing carries over. A 2-hour film does not need it. Rejected.

**C. Off-the-shelf timeline library.** Quick start, but it fights the brand tokens and the Son/Sens/subtitle rules, and clips still need our backend rules. Rejected.

**Decided in conversation:** every clip is editable (including the AI's sounds and all subtitles), which changes backend rules (below). Resize/move applies to unlinked Sens notes too; a note linked to a sound moves with its sound.

## Design

### Web: time and performance

- **Clock store.** `useVideoClock` keeps the `<video>` ref and exposes a small external store (`getTime`, `subscribe`) fed by rAF while playing and by `seeked`/`timeupdate` otherwise. `useClockTime(selector)` (`useSyncExternalStore`) re-renders a component only when its selected value changes (active subtitle index, timecode text). The playhead moves by direct DOM transform from a subscriber, with no React render. `workspace.tsx` no longer reads the time. Stage overlays, `SubtitlesList` (active line), the timecode and the draft default use selectors.
- **Timeline view model** (`lib/timeline-view.ts`, pure): `pxPerSecond` clamped between "fit the film in the viewport" and a max (about 400 px/s, so one frame is a few pixels), `timeToX`/`xToTime`, `zoomAround(anchorTime, anchorX, factor)` (the time under the cursor stays under the cursor), `visibleRange(scrollLeft, width, pps, overscan)`, adaptive ruler steps (from 0.1 s up to 10 min, labels never overlap).
- **Layout.** A native `overflow-x: auto` scroller whose inner width is `duration * pps`; lane labels and the ruler are sticky; the vertical splitter between video and timeline is resizable (`react-resizable-panels`, already installed). Clips are absolutely positioned in px and only those intersecting the visible range plus overscan are mounted.
- **Navigation.** Wheel = horizontal pan; `Ctrl/⌘`+wheel and trackpad pinch = zoom around the cursor; middle-button drag = pan; `+`/`-` zoom, `\` fit all; buttons and a slider in the zoom control; « Ajuster à la sélection ». **Overview bar** above the ruler: the whole film with clip density and a draggable/resizable viewport window. **Follow playhead** while playing (keeps it inside the window; any manual scroll switches it off, pressing play after a seek turns it back on; a toggle shows the state).
- **Lists.** `SubtitlesList` and `PointsList` stop rendering every row (windowing or `content-visibility: auto`, builder's choice); the active row still scrolls into view.

### Web: clips and editing

- **Selection** becomes `{kind: "point", id} | {kind: "line", index} | null`. A subtitle clip is selectable; the right panel shows a `LineInspector` (text with the existing `LineEditor` rules, start/end with `RangeFields`, delete). Double-click a subtitle clip opens its text in the left « Sous-titres » tab.
- **Gestures** (`components/workspace/timeline/clip.tsx` + `lib/clip-drag.ts`, pure logic): pointer capture; 3 px threshold separates a click from a drag; edge zones (8 px, wider on hover, `ew-resize`) trim, the body moves; a tooltip shows start, end and length while dragging; `Échap` cancels; one mutation on release; the drag is local state, so nothing is sent while moving.
- **Rules mirrored client-side** (the API is still the judge): inside `[0, duration]`; sounds at least 0.1 s, subtitles at least 0.2 s; sounds may overlap (stacked rows, as now); subtitles may not overlap each other (the drag stops at the neighbour, it does not push it); a note linked to a sound is not draggable, it follows its sound live and shows a link icon.
- **Snap** (on by default, toggle in the toolbar, `Shift` held inverts it while dragging): targets are the playhead, 0, the film end and every clip's edges in all lanes; threshold 8 px; a vertical guide line shows the target.
- **Keyboard** (a focused clip): `←`/`→` nudge by 0.1 s (`Shift` 1 s), `Alt+←/→` move the end, `Suppr` delete. Hotkeys go through the existing `useHotkeys`/`[data-decision]` pattern; the shortcuts tooltip lists the new ones (zoom, fit, undo, snap, new sound, new subtitle).
- **Add:** subtitle by double-click on an empty spot of its lane (2 s, clamped to the gap, opens the text field) or the « + » in the lane label (at the playhead); sound unchanged (drag on the Son lane, « + »).
- **Remove:** a manual sound is deleted (existing route); an AI sound or note is **rejected** (existing decision, reversible, stays in the log); a subtitle is deleted (existing route). No confirmation dialog: the toast offers « Annuler ».
- **Optimistic updates:** on release the query cache is updated at once and rolled back with a French toast if the API refuses (`lib/queries.ts`: `useMoveSound` generalised to any point, a `useRetimeSubtitle`).
- **Undo/redo** (`lib/edit-history.ts`, pure stack, 50 entries, in memory, cleared on leaving the project): each entry is `{label, run, revert}` built from API calls (a move reverts with the previous range; an AI reject reverts with an accept; a manual-sound delete reverts by re-creating it, with a new id because ids are never reused, and can fail the money gate, which is then reported; a subtitle delete reverts through a restore that keeps its original index and `nature`, see Backend).
- **Lanes:** « Film » (audio waveform, volume/mute), « Sous-titres », « Son », « Sens » (when present). Lane height grows to about 44 px so waveforms and text are readable. Hollow = to decide, filled = accepted, dashed = rejected, as now.
- **Reading-speed hint:** a subtitle above about 20 characters per second is tinted amber with a tooltip; it never blocks (a hint, not a rule).

### Web: sound playback (`lib/sound-mixer.ts`, `hooks/use-sound-playback.ts`)

- **What plays:** the points the export would mix (`son`, status `approuve`/`reecrit`, a `chosen` sound), nothing pending or rejected. Pending candidates keep their existing preview in the inspector and picker.
- **Source:** `urls.libraryAudio(soundId, projectId)`; a tagged-preview clip shows an « aperçu » badge, and the Son lane header says that some paying sounds are not licensed yet and play with markers.
- **Engine:** one `AudioContext`, a decoded-buffer cache keyed by sound and licence state, a monitoring gain per lane. Playback is driven by the `<video>` events: `playing` schedules, `pause`/`waiting`/`seeking` stop everything, `seeked` reschedules, so "play this passage" and scrubbing work with no extra code. Scheduling is a pure function `planSchedule(clips, t, window)` returning for each clip `{when, offset, length, fade, gain}`, where a clip already running starts at `offset = t - start`. Only a rolling window (about 30 s, refilled every 10 s) is scheduled, so a 2-hour film never holds thousands of nodes.
- **Parity with the export:** start from the sound's beginning at `start`, stop at `end`, fade-out `min(0.3, length/3)`, gain `gain_db`, no loop. A sound shorter than its clip ends early (the clip draws the waveform for the real length and hatches the rest); a longer one is cut at the clip's end, as exported.
- **Sync:** video time is the truth; each (re)schedule records the video-time/audio-time pair; a rAF check reschedules when drift exceeds about 60 ms. Moving or trimming a clip while playing reschedules. `ctx.resume()` happens in the play click (autoplay policy).
- **Monitoring volumes** (film, added sounds) live in the transport bar and say they only affect listening in the editor, never the export. A failed fetch/decode marks that clip with an error state and one toast.
- **Long sounds:** buffers are decoded whole, so a very long ambience would be heavy. If the record carries its duration, sounds beyond a threshold (builder's call, a few minutes) fall back to a streamed audio element through a media-element source with the same gain and fade; the library today holds short sounds.

### Backend (`apps/api`)

- `PUT /api/projects/{id}/points/{point_id}/intervalle`: accepted for every `son` point and for `sens` points not tied to a sound (422 « Cette note accompagne un son : déplacez le son. » for a linked note). Same bounds as today, same `runner.lock`/`ensure_editable`/`mark_edited`; linked notes follow. On the first change of an AI point, `proposal.intervalle_ia = [start, end]` keeps the original range (never overwritten). `nature` does not change: it says who chose the content, not when it plays. The decision log is not touched (a timing change is not a decision).
- `DELETE /points/{id}` stays manual-only; AI points use the existing reject decision.
- `PUT /projects/{id}/subtitles/{index}`: body becomes `{fr?, start?, end?}` with at least one field. Rules: `0 <= start < end <= duration`, at least 0.2 s, and no overlap with the neighbouring lines (422 naming the neighbour's times; overlaps already present in generated data are not blamed on an untouched line). On the first retime, `start_ia`/`end_ia` keep the generated times. Exports (SRT/VTT/TTML/MP4/burned copy, `fr_contexte`, `sme`) read the lines, so they follow; the builder checks that context notes still attach to a moved line.
- `POST /projects/{id}/subtitles` accepts an optional restore (`index`, `nature`, `start_ia`, `end_ia`) used only by undo of a deletion, so a restored AI line is not counted as added by the author. Index reuse is safe here because only a deleted line's own index is restored, and only when free.
- **Passport** (`export/passport.py::_who_did_what`): a sound whose range differs from `intervalle_ia` says « moment ajusté par l'auteur·rice »; subtitles add « N ligne(s) recalée(s) par l'auteur·rice » (lines whose times differ from `start_ia`/`end_ia`). The existing `ia` flags and the « aucune relecture enregistrée » rule are unchanged.
- **Film waveform** `GET /api/projects/{id}/waveform` (session, ownership as every project route): peaks computed lazily from `audio.wav` with the stdlib `wave` module in chunks, 20 peaks per second as unsigned bytes with the rate in a header, cached as a file in the project folder. The client downsamples by max when zoomed out. No change to the analysis pipeline.

### Docs

`CLAUDE.md` and `.claude/Asaru_reference_doc.md` (commit both): remove "AI points keep their times", "only manual points can be moved or deleted" (now: any sound can be moved, an AI sound is rejected rather than deleted), "subtitle times untouched", and the missing-features line on subtitle timing edits; add the editor architecture (clock store, timeline view, mixer parity with `mixdown.py`), `intervalle_ia`/`start_ia`, the waveform route, and that editor playback is a listening aid for placed sounds.

## Phases (each one shippable)

1. **Timeline foundation:** clock store, view model, zoom/scroll/overview/follow, virtualised clips and lists, resizable panel, lanes and ruler, zoom hotkeys.
2. **Editing:** drag/trim/move on every clip, snap, subtitle selection and `LineInspector`, add/remove on the timeline, optimistic updates, backend retiming rules, passport wording.
3. **Audio:** mixer and playback of placed sounds, sound waveforms, film waveform lane and route, monitoring volumes.
4. **History and polish:** undo/redo, loop selected clip, reading-speed hint, nudge keys, docs. (Snap moved into phase 2: dragging without it feels broken.)

## Tests

- **Web, `node --test lib/*.test.ts`:** `timeline-view` (zoom keeps the anchor, visible range, tick steps), `clip-drag` (bounds, minimum lengths, neighbour clamp, snap), `planSchedule` (clip not started, running, ended, window, fade parity numbers with `mixdown.py`), `edit-history`. `pnpm typecheck` and `pnpm lint`.
- **API, pytest with `TestClient`:** move an AI sound (range updated, `intervalle_ia` set once, linked notes follow, log untouched), linked note 422, unlinked note moves, subtitle retime (bounds, 0.2 s, neighbour overlap 422, `start_ia` kept), restore on undo keeps `nature`, 401/404 as elsewhere, passport wording, export SRT/VTT times follow, waveform route (peaks length, cache, 404 foreign). `ruff`.
- **Manual, in the browser** (audio sync and feel cannot be asserted by unit tests; this will be said plainly in the report): a script generates a long synthetic project (2 h, about 3,000 lines, about 300 points, short test sounds) to check scrolling and zoom feel, zero React commits per frame outside the playhead and timecode (Profiler), and sound start/stop against the picture on a short clip.

## Left to the builder

Pixel constants, zoom limits, snap threshold, French wording of tooltips and messages, extra hotkeys, the windowing technique for lists, the streamed-audio threshold, frame-step size (use the project's frame rate if the probe stores it, else 0.04 s), the exact restore mechanism for an undone subtitle deletion (the passport rule above is the constraint), how context notes attach to a retimed line at export.

## My calls, to check

Unlinked Sens notes are editable in time; linked ones follow their sound. AI sounds and notes are "removed" by rejecting (reversible, logged). A timing change is not a decision and not logged, only recorded as `intervalle_ia`/`start_ia`. Minimum subtitle length 0.2 s, no subtitle overlap, sounds may overlap. Snap on by default, `Shift` inverts. No confirmation on delete, toast with undo. Editor playback plays only what the export would mix. Waveform of the film computed lazily by a new route. Undo covers timeline edits only. Snap pulled into phase 2. This doc in English.

## As built: where the code differs from the design above

- **Right-click menu: not built.** `Suppr` and the inspector's buttons delete (or, for the AI's clips, reject).
- **Undo scope.** Moving/trimming any clip, adding or deleting a subtitle, adding or deleting a manual sound. Rejecting an AI clip with `Suppr` is a decision and has no undo (a point that was « à traiter » cannot go back to it); the inspector can place it again.
- **Subtitle add** does not check overlaps (as before); the lane's double-click and « + » pick a free gap (`lib/subtitle-span.ts`), and the retime rules (no overlap, 0.2 s) apply to every later move.
- **Level of detail** was added after a 2-hour test: clips narrower than 7 px are painted on a canvas, not mounted (`timeline/density.tsx`), and the zoom state lives inside `Timeline` (the workspace asks it through `TimelineHandle`).
- **Sound decoding** goes through an `OfflineAudioContext`, so waveforms and the first play do not wait for a click. The streamed fallback for very long sounds was **not** built: every sound is decoded whole (fine for the library's effects and ambiences).
- **Sticky clip labels** (a label that stays visible while its clip is half scrolled out) were not built.
- Added beyond the design: loop on the selected clip (`L`), `,` and `.` frame steps (25 fps), `Z` zoom to the selected clip, `N` new sound at the playhead, edge auto-scroll while dragging, middle-button pan, a reading-speed hint on subtitle clips (above 20 characters per second).
- **Follow-up (same day, after the user's screen recording and review):**
  - *Bug found in the recording:* at fit zoom the last ruler label spilled past the end of the track, so the timeline overflowed by about 35 px. On Windows (classic scrollbars) a horizontal scrollbar then appeared and disappeared during playback, the view scrolled sideways by itself, and a drag near the right edge ran the clip's end away (autoscroll). Fixed: labels that would spill are left out, the inner container is `overflow-x: clip`, autoscroll only runs when the timeline can scroll.
  - *Cultural notes by hand:* `POST /api/projects/{id}/notes` (see CLAUDE.md); a Sens lane drag, its « + » or `M` opens `NewNotePanel`. The Sens lane is now always shown.
  - *Subtitles, sounds and notes are added the same way:* a drag on the Subtitles lane draws the subtitle (kept in the free gap), as on Son and Sens. The element being added is a real dashed clip that can be moved and trimmed before it is confirmed; the right-hand form follows it.
  - *Giving up an addition:* `Échap`, a click on empty space (a lane, or the strip under the lanes), or « Annuler ». Undo covers adding and deleting a note like a sound.
  - Hotkeys added: `T` new subtitle, `M` new note (`N` new sound as before).
  - A note form is `noValidate`: its range fields are number inputs with a 0.1 step, and the browser silently blocked the submit for a range like 26.29.
- **Measured** (Chrome, production build, a generated 2-hour film with 3,000 subtitle lines and 300 sounds): no long task during 5 s of playback, zoom and pan in tasks of 50-80 ms. Audio drift over 12 s of playback: 9 ms. The feel of sync by ear was not judged by a person.
