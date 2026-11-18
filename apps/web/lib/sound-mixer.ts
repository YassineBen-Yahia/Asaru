/**
 * Plays the placed sounds along the film in the editor, the way the export mixes them (asaru/export/mixdown.py):
 * each sound starts from its beginning at the clip's start, is cut at the clip's end after a fade-out of
 * `min(0.3, length / 3)` seconds, at its own gain, never looped. The film's own track is the <video>'s, untouched.
 *
 * `planSchedule` is pure (and tested); `SoundMixer` turns its plan into Web Audio nodes, with the video's clock as
 * the only truth: every (re)start records which video time matches which audio time.
 */

import { SOUND_PEAKS_PER_SECOND, peaksFromChannels, type Peaks } from "./waveform.ts"

/** A placed sound, as the mix needs it. */
export interface MixClip {
  /** Point id. */
  id: string
  /** What to fetch and decode (one per sound and licence state). */
  url: string
  start: number
  end: number
  gainDb: number
}

/** The waveform of a decoded sound and how long it really is. */
export interface SoundWave extends Peaks {
  duration: number
}

export interface Scheduled {
  id: string
  /** Seconds from the planning time until the sound starts (0 = already running). */
  when: number
  /** Where in the sound to start (seconds), when the plan begins in the middle of the clip. */
  offset: number
  /** How long the sound plays, from `when`. */
  length: number
  /** Linear gain at `when` (the fade-out may already have begun). */
  startGain: number
  /** Seconds after `when` at which the fade-out starts, and the end of it (= `length`). */
  fadeFrom: number
  /** Linear gain of the clip (from `gain_db`). */
  gain: number
}

/** Same minimum as `mixdown.py`. */
const MIN_LENGTH_S = 0.1
const MAX_FADE_S = 0.3

export const fadeFor = (length: number) => Math.min(MAX_FADE_S, length / 3)
export const dbToGain = (db: number) => 10 ** (db / 20)

/** What to start for one clip when the film is at `t`, or null when it is over. */
export function planClip(c: MixClip, t: number): Scheduled | null {
  const length = Math.max(MIN_LENGTH_S, c.end - c.start)
  const offset = Math.max(0, t - c.start)
  const remaining = length - offset
  if (remaining <= 1e-6) return null
  const fade = fadeFor(length)
  const fadeStartInClip = length - fade
  return {
    id: c.id,
    when: Math.max(0, c.start - t),
    offset,
    length: remaining,
    startGain: offset > fadeStartInClip ? Math.max(0, remaining / fade) : 1,
    fadeFrom: Math.max(0, fadeStartInClip - offset),
    gain: dbToGain(c.gainDb),
  }
}

/** What to start for the clips that run, or begin, between `t` and `t + horizon` (video seconds). */
export function planSchedule(clips: MixClip[], t: number, horizon: number): Scheduled[] {
  const out: Scheduled[] = []
  for (const c of clips) {
    if (c.start >= t + horizon) continue
    const plan = planClip(c, t)
    if (plan) out.push(plan)
  }
  return out
}

/** A key that changes whenever the audio of a clip would: an edit then replaces what was scheduled. */
export const clipKey = (c: MixClip) => `${c.id}|${c.url}|${c.start}|${c.end}|${c.gainDb}`

const HORIZON_S = 30
const REFILL_S = 10
/** The video and the audio are re-aligned when they drift further than this. */
export const DRIFT_S = 0.1

interface Running {
  key: string
  source: AudioBufferSourceNode
  gain: GainNode
}

export class SoundMixer {
  private ctx: AudioContext | null = null
  private master: GainNode | null = null
  private buffers = new Map<string, Promise<AudioBuffer | null>>()
  private running = new Map<string, Running>()
  /** Clips that played to their end since the last (re)start: not scheduled again. */
  private finished = new Set<string>()
  private clips: MixClip[] = []
  private anchor = { audio: 0, video: 0 }
  private filledUntil = 0
  private playing = false
  private volume = 1
  private onError: (clip: MixClip) => void = () => {}
  private onWave: (url: string, wave: SoundWave) => void = () => {}

  /** Told when a sound has been decoded: its waveform, for the clips on the timeline. */
  setWaveHandler(fn: (url: string, wave: SoundWave) => void) {
    this.onWave = fn
  }

  /** Told when a sound could not be fetched or decoded. */
  setErrorHandler(fn: (clip: MixClip) => void) {
    this.onError = fn
  }

  private context(): AudioContext | null {
    if (this.ctx) return this.ctx
    const Ctor = typeof window !== "undefined" ? (window.AudioContext ?? (window as never as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext) : undefined
    if (!Ctor) return null
    this.ctx = new Ctor()
    this.master = this.ctx.createGain()
    this.master.gain.value = this.volume
    this.master.connect(this.ctx.destination)
    return this.ctx
  }

  setVolume(v: number) {
    this.volume = v
    if (this.master && this.ctx) this.master.gain.setTargetAtTime(v, this.ctx.currentTime, 0.015)
  }

  /**
   * The clips to play, in video time. While playing, only what changed is replaced: a sound that is sounding and
   * was not edited keeps playing without a gap.
   */
  setClips(clips: MixClip[], videoTime: number) {
    const before = new Set(this.clips.map(clipKey))
    this.clips = clips
    for (const c of clips) void this.load(c)
    if (!this.playing) return
    if (clips.length === before.size && clips.every((c) => before.has(clipKey(c)))) return
    this.filledUntil = videoTime // forces `fill` to look at the whole window again
    this.fill(videoTime)
  }

  /**
   * Fetches and decodes a sound once (the cache is by URL, which carries the licence state). Decoding goes through
   * an offline context, which the browser lets run before any click: the sounds are ready when the user plays.
   */
  private load(clip: MixClip): Promise<AudioBuffer | null> {
    const cached = this.buffers.get(clip.url)
    if (cached) return cached
    const promise = (async () => {
      try {
        const Offline = typeof window !== "undefined" ? window.OfflineAudioContext : undefined
        if (!Offline) return null
        const res = await fetch(clip.url, { credentials: "include" })
        if (!res.ok) throw new Error(String(res.status))
        const buffer = await new Offline(2, 1, 48000).decodeAudioData(await res.arrayBuffer())
        const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i))
        this.onWave(clip.url, {
          peaks: peaksFromChannels(channels, buffer.sampleRate, SOUND_PEAKS_PER_SECOND),
          perSecond: SOUND_PEAKS_PER_SECOND,
          duration: buffer.duration,
        })
        return buffer
      } catch {
        this.buffers.delete(clip.url) // retried on the next start
        this.onError(clip)
        return null
      }
    })()
    this.buffers.set(clip.url, promise)
    return promise
  }

  /** (Re)starts the mix at a video time: call it when the video plays, or when it jumps while playing. */
  start(videoTime: number) {
    const ctx = this.context()
    if (!ctx) return
    // Several events announce the same start (playing, seeked): when the mix is already on the picture, keep it.
    const drift = this.drift(videoTime)
    if (drift !== null && Math.abs(drift) < 0.03) return
    this.playing = true
    void ctx.resume()
    this.resync(videoTime)
  }

  stop() {
    this.playing = false
    this.stopAll()
  }

  /** Re-aligns after a drift: stops everything and schedules again from where the video is. */
  resync(videoTime: number) {
    const ctx = this.ctx
    if (!ctx) return
    this.stopAll()
    this.anchor = { audio: ctx.currentTime + 0.02, video: videoTime }
    this.filledUntil = videoTime
    this.fill(videoTime)
  }

  /** How far the audio is from the video, in seconds (positive = audio late). Null when nothing is running. */
  drift(videoTime: number): number | null {
    const ctx = this.ctx
    if (!ctx || !this.playing) return null
    return videoTime - (this.anchor.video + (ctx.currentTime - this.anchor.audio))
  }

  /** Schedules the clips that start in the next window (called every few seconds while playing). */
  fill(videoTime: number) {
    const ctx = this.ctx
    if (!ctx || !this.master || !this.playing) return
    if (this.filledUntil - videoTime > REFILL_S) return
    const wanted = new Set(this.clips.map(clipKey))
    // Edited or removed clips: what was scheduled for them goes.
    for (const [key, r] of this.running) {
      if (!wanted.has(key)) {
        this.release(r)
        this.running.delete(key)
      }
    }
    const byId = new Map(this.clips.map((c) => [c.id, c]))
    for (const plan of planSchedule(this.clips, videoTime, HORIZON_S)) {
      const clip = byId.get(plan.id)!
      const key = clipKey(clip)
      if (this.running.has(key) || this.finished.has(key)) continue
      void this.schedule(clip, key)
    }
    this.filledUntil = videoTime + HORIZON_S
  }

  private async schedule(clip: MixClip, key: string) {
    const buffer = await this.load(clip)
    const ctx = this.ctx
    if (!buffer || !ctx || !this.master || !this.playing || this.running.has(key)) return
    // The sound may have been late to decode: plan from where the video is now.
    const videoNow = this.anchor.video + (ctx.currentTime - this.anchor.audio)
    const plan = planClip(clip, videoNow)
    if (!plan || plan.length < 0.01) return
    const at = ctx.currentTime + plan.when
    const node = ctx.createGain()
    const level = plan.gain * plan.startGain
    node.gain.setValueAtTime(level, at)
    node.gain.setValueAtTime(level, at + Math.min(plan.fadeFrom, plan.length))
    node.gain.linearRampToValueAtTime(0, at + plan.length)
    const source = ctx.createBufferSource()
    source.buffer = buffer
    source.connect(node)
    node.connect(this.master)
    // The sound may be shorter than the clip: it then simply ends (as in the export).
    // A sound shorter than its clip has already ended when the film jumps past its end: nothing to start.
    if (plan.offset >= buffer.duration - 0.005) return
    const offset = plan.offset
    source.start(at, offset, Math.max(0, Math.min(plan.length, buffer.duration - offset)))
    source.onended = () => {
      this.running.delete(key)
      this.finished.add(key)
      source.disconnect()
      node.disconnect()
    }
    this.running.set(key, { key, source, gain: node })
  }

  private release(r: Running) {
    try {
      r.gain.gain.cancelScheduledValues(0)
      r.source.onended = null
      r.source.stop()
      r.source.disconnect()
      r.gain.disconnect()
    } catch {
      // already stopped
    }
  }

  private stopAll() {
    for (const r of this.running.values()) this.release(r)
    this.running.clear()
    this.finished.clear()
  }

  dispose() {
    this.stop()
    void this.ctx?.close()
    this.ctx = null
    this.master = null
    this.buffers.clear()
  }
}
