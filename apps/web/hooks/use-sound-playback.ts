"use client"

import { useEffect, useMemo, useState } from "react"
import { toast } from "sonner"

import type { VideoClock } from "@/hooks/use-video-clock"
import { urls, type LibrarySound, type Point } from "@/lib/api"
import { KEPT } from "@/lib/points"
import { DRIFT_S, SoundMixer, type MixClip, type SoundWave } from "@/lib/sound-mixer"

function applyLevel(video: HTMLVideoElement, volume: number, muted: boolean) {
  video.volume = volume
  video.muted = muted
}

/**
 * Plays the sounds placed in the film along the video, as the export would mix them. A paying sound the project
 * holds no licence for plays as the tagged preview (the same file the sound pages serve): `previewIds` lists the
 * points in that case so the timeline can say so.
 */
export function useSoundPlayback({
  clock,
  projectId,
  points,
  library,
  licensed,
  soundsVolume,
  soundsMuted,
  filmVolume,
  filmMuted,
}: {
  clock: VideoClock
  projectId: string
  points: Point[]
  library: Record<string, LibrarySound>
  /** Library ids this project holds the licence of. */
  licensed: string[]
  soundsVolume: number
  soundsMuted: boolean
  filmVolume: number
  filmMuted: boolean
}) {
  const [mixer] = useState(() => new SoundMixer())
  const [decoded, setDecoded] = useState<Map<string, SoundWave>>(() => new Map())

  const { clips, previewIds } = useMemo(() => {
    const clips: MixClip[] = []
    const previewIds = new Set<string>()
    for (const p of points) {
      if (p.type !== "son" || !KEPT.includes(p.status) || !p.proposal.chosen) continue
      const sound = library[p.proposal.chosen]
      if (!sound) continue
      const tagged = sound.prix_detail.total > 0 && !sound.est_a_moi && !licensed.includes(sound.id)
      if (tagged) previewIds.add(p.id)
      clips.push({
        id: p.id,
        // The fragment only tells the clean file from the tagged one in the cache; the server never sees it.
        url: `${urls.soundAudio(sound.id, projectId)}#${tagged ? "apercu" : "licence"}`,
        start: p.start,
        end: p.end,
        gainDb: p.proposal.gain_db ?? 0,
      })
    }
    return { clips, previewIds }
  }, [points, library, licensed, projectId])

  // The waveforms of the sounds, as they get decoded.
  useEffect(() => {
    mixer.setWaveHandler((url, wave) => setDecoded((old) => new Map(old).set(url, wave)))
  }, [mixer])

  const waves = useMemo(() => {
    const out = new Map<string, SoundWave>()
    for (const c of clips) {
      const wave = decoded.get(c.url)
      if (wave) out.set(c.id, wave)
    }
    return out
  }, [clips, decoded])

  // The clips (and any edit of them, while playing).
  useEffect(() => {
    mixer.setClips(clips, clock.getTime())
  }, [mixer, clips, clock])

  useEffect(() => {
    mixer.setVolume(soundsMuted ? 0 : soundsVolume)
  }, [mixer, soundsVolume, soundsMuted])

  // The film's own track is the <video>'s.
  useEffect(() => {
    const v = clock.ref.current
    if (!v) return
    applyLevel(v, filmVolume, filmMuted)
  }, [clock.ref, filmVolume, filmMuted])

  // Follow the video: play starts the mix, anything that stops or moves the picture stops or moves it too.
  useEffect(() => {
    const v = clock.ref.current
    if (!v) return
    const warned = new Set<string>()
    mixer.setErrorHandler((clip) => {
      if (warned.has(clip.url)) return
      warned.add(clip.url)
      toast.error("Un son placé n'a pas pu être chargé : il ne sera pas entendu dans l'éditeur.")
    })
    const now = () => v.currentTime
    const onPlaying = () => mixer.start(now())
    const onStop = () => mixer.stop()
    const onSeeked = () => {
      if (!v.paused) mixer.start(now())
    }
    const events: [string, () => void][] = [
      ["playing", onPlaying],
      ["pause", onStop],
      ["waiting", onStop],
      ["seeking", onStop],
      ["ended", onStop],
      ["seeked", onSeeked],
    ]
    for (const [name, fn] of events) v.addEventListener(name, fn)
    // Keep the audio on the picture: re-align after a drift, refill the schedule window as the film goes on.
    const timer = window.setInterval(() => {
      if (v.paused) return
      const drift = mixer.drift(now())
      if (drift !== null && Math.abs(drift) > DRIFT_S) mixer.resync(now())
      else mixer.fill(now())
    }, 400)
    if (!v.paused) mixer.start(now())
    return () => {
      for (const [name, fn] of events) v.removeEventListener(name, fn)
      window.clearInterval(timer)
      mixer.stop()
    }
  }, [clock.ref, mixer])

  useEffect(() => () => mixer.dispose(), [mixer])

  return { previewIds, waves }
}
