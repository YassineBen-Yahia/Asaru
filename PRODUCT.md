# Product

<!-- impeccable:product-schema 1 -->

> Written without an interview: the user asked to go from brief to build without review stops. Every fact below
> comes from the repository (README, `.claude/CLAUDE.md`, the app's copy) or the user's brief. Lines marked
> *(assumption)* are inferences to confirm.

## Platform

web

## Users

- **Tunisian independent filmmakers** (and their small post-production teams) preparing a film or clip for foreign
  audiences: festivals, distributors, diaspora screenings. They have neither the time nor the budget to find, by hand,
  everything that will be lost abroad. One person decides everything; there are no roles.
- **Sound creators** who record real Tunisian sounds (souks, streets, the call to prayer) and publish them to the
  library, earning credits when a film licenses them.
- **The public** (festival programmers, viewers, journalists) who check a film's ethics passport in the public
  registry, without an account.

## Product Purpose

Asaru prepares a Tunisian film for foreign audiences **without modifying the work**: French subtitles of the darija,
cultural notes for references that do not travel, real Tunisian sounds where sound is missing, subtitles for deaf and
hard-of-hearing viewers. The AI proposes, a human decides, and an ethics passport records who did what. Success: a
filmmaker exports a travel kit they trust, and anyone can verify what the AI did.

## Positioning

The film is never altered (the video stream is copied, never re-encoded, checked by its fingerprint), every AI
proposal waits for a human decision, and the export carries a public, verifiable record of who did what — the AI or
the author. Sounds come from real recordings with their creators' consent, never generated.

## Operating Context

Desktop browser, long editing sessions on a video timeline (subtitles, Son and Sens lanes, waveform), dark or light
room. The language of the product is French; the films speak Tunisian darija (shown in Arabic script). Hackathon
context: IA Éthique 360 (OIF / INSAT Tunis).

## Capabilities and Constraints

- Real: transcription and translation, cultural notes from a glossary + LLM, human decisions, full export (MP4 with
  soft subtitle tracks, burned-in viewing copy, SRT/VTT/TTML, passport), public registry with bounded sealing of a
  film's identity, accounts, credits ledger, sound marketplace with licences.
- Simulated: buying credit packs and withdrawing gains move no real money; amounts are provisional; sound analysis
  returns fixed events. The UI must never promise more than the backend does.
- All user-facing text is French. Currency is « crédits », never « pièces ».

## Brand Commitments

- Name: Asaru. Logo set in Manrope SemiBold, inlined as paths (`components/brand/logo-paths.ts`).
- Palette in code: teal `#2E6F6A` (light teal `#5FA8A0` in dark), ink `#1A1D1C`, paper `#F4F0E8`; `son` = Sidi Bou
  Saïd blue, `sens` = saffron ochre, reserved for those two point types.
- Voice: plain, honest, never more than is true (« never claim more than is true »). Speaks from Asaru to its users,
  not from a developer to a developer.
- The user asked to try the Saans typeface (Displaay, commercial licence) for the interface.

## Evidence on Hand

- 3 real team recordings in `apps/api/data/library/sounds/` (author, licence and place still unknown).
- A 10-entry cultural glossary, all draft (no Tunisian reviewer yet).
- No testimonials, customers, festival partners, measured energy figures or usage numbers exist: never invent them.

## Product Principles

1. The work is never modified; Asaru adds layers beside it.
2. The AI proposes, a person decides, and the record says which did what.
3. Never claim more than is true; unmeasured is written « non mesuré ».
4. Real sounds, real consent, real creators paid.
5. Transparency is public: anyone can check a passport without an account.

## Accessibility & Inclusion

WCAG AA contrast in both themes (already checked for the token pairs). Subtitles for deaf and hard-of-hearing viewers
(SME) are part of the product itself. Respect `prefers-reduced-motion`.
