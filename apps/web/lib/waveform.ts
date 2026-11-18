/**
 * Waveform maths with no DOM. A waveform is a list of peaks, one byte (0-255) per `1 / perSecond` of a second, as
 * the API serves the film's (asaru/core/waveform.py) and as `peaksFromChannels` computes a sound's.
 */

/** Peaks per second of the film's waveform (`core.waveform.PEAKS_PER_SECOND`). */
export const FILM_PEAKS_PER_SECOND = 20
/** Peaks per second of a sound's waveform (sounds are short: a finer drawing costs nothing). */
export const SOUND_PEAKS_PER_SECOND = 100

export interface Peaks {
  peaks: Uint8Array
  perSecond: number
}

/** The peaks of decoded audio: the loudest sample of every channel in each bucket. */
export function peaksFromChannels(channels: Float32Array[], sampleRate: number, perSecond: number): Uint8Array {
  const length = channels[0]?.length ?? 0
  const bucket = Math.max(1, Math.floor(sampleRate / perSecond))
  const out = new Uint8Array(Math.ceil(length / bucket))
  for (let b = 0; b < out.length; b++) {
    let peak = 0
    const end = Math.min(length, (b + 1) * bucket)
    for (const data of channels) {
      for (let i = b * bucket; i < end; i++) {
        const v = Math.abs(data[i])
        if (v > peak) peak = v
      }
    }
    out[b] = Math.min(255, Math.round(peak * 255))
  }
  return out
}

/**
 * `count` bars between two times (seconds), each the loudest peak of its slice, from 0 to 1. A time with no peak
 * (past the end of the sound) is 0.
 */
export function barsFor(wave: Peaks, from: number, to: number, count: number): Float32Array {
  const bars = new Float32Array(Math.max(0, count))
  if (!bars.length || to <= from) return bars
  const span = (to - from) / bars.length
  for (let i = 0; i < bars.length; i++) {
    const a = Math.max(0, Math.floor((from + i * span) * wave.perSecond))
    const b = Math.min(wave.peaks.length, Math.max(a + 1, Math.ceil((from + (i + 1) * span) * wave.perSecond)))
    let peak = 0
    for (let k = a; k < b; k++) if (wave.peaks[k] > peak) peak = wave.peaks[k]
    bars[i] = peak / 255
  }
  return bars
}

/** Perceived height of a bar: quiet parts stay visible (a square root, as editors do) without hiding loud ones. */
export const barHeight = (bar: number) => Math.sqrt(bar)
