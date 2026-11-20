# Landing page and UI overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Asaru a public landing page on `/`, motion components adapted from React Bits, a French date picker, clearer navigation between the public site and the app, a new type system, and user-facing copy throughout.

**Architecture:** Web only, except a pass over API error messages. New public route `app/(public)/page.tsx` replaces the `/` redirect; a shared `PublicHeader` reads the session through a 401-tolerant `useOptionalMe`. Motion components live in `components/motion/`, each rewritten from the React Bits source with lucide icons, Asaru tokens and French strings, with the pure parts in `lib/` and tested by `node --test`.

**Tech Stack:** Next.js 16 App Router, React 19, shadcn/ui (radix, nova) + Tailwind v4, TanStack Query, react-day-picker + date-fns (added by `shadcn add calendar popover`), `next/font/google` (Onest, Geist Mono).

**Spec:** `docs/superpowers/specs/2026-11-18-landing-refonte-ui-design.md`

## Global Constraints

- All visible text in French, vouvoiement; currency « crédits »; keep the « Mode simulé » badge; never write « prototype », « simulé », « provisoire » elsewhere, never promise real money.
- No testimonials, partners, usage figures or prices on the landing page.
- Public pages (`/`, `/registre*`) never call `useMe` (its 401 redirects to `/connexion`).
- Saans is declared with `local()` sources only; no Saans file is downloaded or served.
- Every animated component honours `prefers-reduced-motion`; no new dependency besides `react-day-picker`, `date-fns` (shadcn calendar).
- Editor behaviour (timeline, drags, hotkeys) unchanged.
- Web checks: `pnpm typecheck`, `pnpm lint`, `pnpm test` from `apps/web`; API: `python -m pytest -q`, `python -m ruff check asaru scripts tests` from `apps/api`.
- No commits: the author commits. No subagents.

## Review Focus

1. Visitor without a session opens `/`: the page renders, no redirect to `/connexion` (Task 3: `useOptionalMe` returns `null` on 401; checked in the browser run of Task 11).
2. Browser without WebGL2 or with reduced motion: the hero shows the ink stage and text, no blank or frozen error (Task 2 guards; Task 11 check).
3. Date picker with a `min` of today: past days disabled, a value typed as `"2026-11-18"` round-trips through the calendar without a timezone shift (Task 5: `lib/day.test.ts`).
4. Sound player on a sound with no file, or a file that fails to load: says so in words, no dead controls (Task 6).
5. Upload chip at 0 % and 100 %, and on error: fill matches the fraction, error shows « échec » (Task 4: `lib/call-chip.test.ts` for the label/fraction helpers).

---

### Task 1: Type system and global tokens

**Files:**
- Modify: `apps/web/app/layout.tsx`, `apps/web/app/globals.css`

- [ ] **Step 1:** In `layout.tsx` replace Manrope by `Onest` (`variable: "--font-onest"`) and add `Geist_Mono` (`--font-geist-mono`); keep `IBM_Plex_Sans_Arabic`. Add `metadata.description` copy for the landing.
- [ ] **Step 2:** In `globals.css`: `@font-face { font-family: "Saans"; src: local("Saans Variable"), local("Saans"); font-weight: 100 900; font-display: swap; }` with a comment saying where to add `url()` once the web licence is bought; `--font-sans: "Saans", var(--font-onest), ui-sans-serif, system-ui, sans-serif`; `--font-mono: var(--font-geist-mono), ui-monospace, monospace`; `--font-display` = `--font-sans`; `::selection` in teal tints, `caret-color: var(--primary)`, thin themed scrollbars (`scrollbar-color`), `h1,h2,h3 { text-wrap: balance }`.
- [ ] **Step 3:** Run `pnpm typecheck` → no errors.

### Task 2: SlicedWaves

**Files:**
- Create: `apps/web/components/motion/sliced-waves.tsx`

**Interfaces:**
- Produces: `export function SlicedWaves(props: SlicedWavesProps): JSX.Element` with the React Bits props (`color1..3`, `ribbons`, `amplitude`, `speed`, `position`, `fade`, `paused`, `className`…).

- [ ] **Step 1:** Port the React Bits source (scratchpad copy) to project style (double quotes, no semicolons, `cn`), named export, `"use client"`. Keep the reduced-motion and visibility handling; if `getContext("webgl2")` or a program link fails, return early leaving the container empty.
- [ ] **Step 2:** `pnpm typecheck && pnpm lint` → clean.

### Task 3: Optional session and public header

**Files:**
- Modify: `apps/web/lib/queries.ts`, `apps/web/app/(public)/layout.tsx`
- Create: `apps/web/components/app-shell/public-header.tsx`, `apps/web/components/app-shell/site-footer.tsx`

**Interfaces:**
- Produces: `useOptionalMe(): UseQueryResult<MeOut | null>` (key `["me", "optional"]`; queryFn calls `api.me()` and returns `null` when it throws `ApiError` with `status === 401`; `retry: false`).
- Produces: `PublicHeader({ variant?: "solid" | "overlay" })`, `SiteFooter()`.

- [ ] **Step 1:** Add `useOptionalMe` in `queries.ts` next to `useMe`.
- [ ] **Step 2:** `PublicHeader`: logo → `/`; nav « Comment ça marche » (`/#programme`), « Registre public » (`/registre`); right side: session → « Mes projets » (`/projets`), else « Se connecter » (ghost) + « Créer un compte ». `overlay` variant is transparent on the ink hero.
- [ ] **Step 3:** `(public)/layout.tsx` drops its own header; registry pages wrap content with `PublicHeader` + `main` + `SiteFooter` via a small `RegistryShell` in the layout of `registre/` (create `app/(public)/registre/layout.tsx`), so `/` controls its own hero header.
- [ ] **Step 4:** `pnpm typecheck` → clean.

### Task 4: CallChip and ThoughtLine, used by analysis and uploads

**Files:**
- Create: `apps/web/components/motion/call-chip.tsx`, `apps/web/components/motion/thought-line.tsx`, `apps/web/lib/call-chip.ts`, `apps/web/lib/call-chip.test.ts`
- Modify: `apps/web/components/workspace/analysis-view.tsx`, `apps/web/components/projects/new-project-view.tsx`, `apps/web/components/library/publish-sound-view.tsx`, `apps/web/components/kit/kit-view.tsx` (export running), `apps/web/app/globals.css` (keyframes)

**Interfaces:**
- Produces (`lib/call-chip.ts`): `type ChipStatus = "idle" | "running" | "done" | "error"`; `CHIP_WORDS: Record<ChipStatus, string>` = `{ idle: "en attente", running: "en cours", done: "terminé", error: "échec" }`; `formatElapsed(ms: number): string` (`< 10 000` → `"850 ms"`, else `"12,4 s"`, `≥ 60 000` → `"1 min 05 s"`); `clampFraction(x: number): number` (NaN → 0, clamp 0..1).
- Produces: `CallChip({ icon: LucideIcon, name: string, detail?: string, status: ChipStatus, expectedMs?: number, progress?: number, elapsedMs?: number, showTimer?: boolean, onRetry?: () => void, className?: string })`. With `progress` set, fill = `scaleX(progress)` (no time-based fill); with `elapsedMs` set, the timer shows that value (server-measured durations) instead of a live clock.
- Produces: `ThoughtLine({ label: string, doneLabel: string, working: boolean, steps?: ReactNode[], startedAt?: number, className?: string })`.

- [ ] **Step 1: Write the failing test** `lib/call-chip.test.ts`:

```ts
assert.equal(formatElapsed(850), "850 ms")
assert.equal(formatElapsed(12_400), "12,4 s")
assert.equal(formatElapsed(65_000), "1 min 05 s")
assert.equal(clampFraction(Number.NaN), 0)
assert.equal(clampFraction(1.4), 1)
assert.equal(CHIP_WORDS.error, "échec")
```

- [ ] **Step 2:** `pnpm test` → fails (module missing).
- [ ] **Step 3:** Implement `lib/call-chip.ts`, then the two components (CSS transitions + keyframes `thought-breathe`, `thought-shimmer` in `globals.css`, disabled under `motion-reduce`).
- [ ] **Step 4:** `pnpm test` → passes.
- [ ] **Step 5:** AnalysisView: `ThoughtLine` heading (« Asaru analyse votre clip… » / « Analyse terminée »), each job a `CallChip` (`elapsedMs = job.duration_s*1000` when done, `expectedMs` from clip duration while running); failure keeps the alert and retry. New project and publish views: the upload `Progress` becomes a `CallChip` with `progress`. Kit export running state shows a chip.
- [ ] **Step 6:** `pnpm typecheck && pnpm lint` → clean.

### Task 5: Date picker

**Files:**
- Create (shadcn): `apps/web/components/ui/calendar.tsx`, `apps/web/components/ui/popover.tsx`; create `apps/web/components/ui/date-picker.tsx`, `apps/web/lib/day.ts`, `apps/web/lib/day.test.ts`
- Modify: `components/kit/export-summary-dialog.tsx`, `components/registry/my-entries.tsx`, `components/registry/report-dialog.tsx`, `components/registry/admin-reports-view.tsx`

**Interfaces:**
- Produces (`lib/day.ts`): `toDay(d: Date): string` (local calendar date → `"YYYY-MM-DD"`), `fromDay(s: string): Date | undefined` (→ local midnight; `undefined` on invalid), `todayDay(): string` (UTC, like the API), `addMonths(day: string, n: number): string` (clamps to month end: `addMonths("2026-01-31", 1) === "2026-02-28"`).
- Produces: `DatePicker({ id?: string, value: string, onChange: (day: string) => void, min?: string, max?: string, presets?: { label: string; months: number }[], placeholder?: string, disabled?: boolean, className?: string })`.

- [ ] **Step 1: Write the failing test** `lib/day.test.ts`: `toDay(fromDay("2026-11-18")!) === "2026-11-18"`; `fromDay("2026-02-30") === undefined`; `fromDay("") === undefined`; `addMonths("2026-01-31", 1) === "2026-02-28"`; `addMonths("2026-11-18", 12) === "2027-11-18"`.
- [ ] **Step 2:** `pnpm test` → fails.
- [ ] **Step 3:** Implement `lib/day.ts`; run `pnpm dlx shadcn@latest add calendar popover` (accept); build `DatePicker` (button label via `publicationDay`, `Calendar mode="single" locale={fr} weekStartsOn={1} captionLayout="dropdown"`, `disabled` matcher from `min`/`max`, presets row).
- [ ] **Step 4:** `pnpm test` → passes.
- [ ] **Step 5:** Replace the four `type="date"` inputs. Seal dialog presets: « Dans 3 mois » (3), « Dans 6 mois » (6), « Dans 1 an » (12).
- [ ] **Step 6:** `pnpm typecheck && pnpm lint` → clean.

### Task 6: ElasticSlider and AudioPlayer

**Files:**
- Create: `apps/web/components/motion/elastic-slider.tsx`, `apps/web/components/audio-player.tsx`
- Modify: `components/library/sound-badges.tsx` (`SoundPlayer`), `components/library/publish-sound-view.tsx` (local preview), `components/workspace/video-stage.tsx` (`VolumeControl`)

**Interfaces:**
- Produces: `ElasticSlider({ value: number, min?: number, max?: number, step?: number, onChange: (v: number) => void, onChangeEnd?: (v: number) => void, ariaLabel: string, valueText?: (v: number) => string, disabled?: boolean, className?: string, thickness?: number, activeThickness?: number })` (controlled only; no icons inside; rubber stretch past ends).
- Produces: `AudioPlayer({ src: string, label: string, preload?: "none" | "metadata", compact?: boolean, className?: string })`: play/pause button, `ElasticSlider` for position (seeks on change), `timecode(current) / timecode(duration)`; on `error` event shows « Lecture impossible » instead of controls.

- [ ] **Step 1:** Port the slider (spring loop, rubber band, keyboard, focus-visible) with tokens (`--primary` range, `--muted` track).
- [ ] **Step 2:** Build `AudioPlayer` on a hidden `<audio>`; one playing at a time is not required.
- [ ] **Step 3:** Swap `SoundPlayer`'s and the publish preview's `<audio controls>`; `VolumeControl` uses `ElasticSlider` (0..1, step 0.05, `valueText` « 80 % »).
- [ ] **Step 4:** `pnpm typecheck && pnpm lint` → clean.

### Task 7: Pack cards (PixelCard inspiration) and credits page

**Files:**
- Create: `apps/web/components/motion/pixel-meter.tsx`, `apps/web/lib/pixel-meter.ts`, `apps/web/lib/pixel-meter.test.ts`
- Modify: `apps/web/components/billing/credits-view.tsx`

**Interfaces:**
- Produces (`lib/pixel-meter.ts`): `meterHeights(columns: number, level: number, seed: number): number[]` — per-column target height in rows (0..1 fraction), deterministic for a seed, mean ≈ `level`, each value clamped 0..1.
- Produces: `PixelMeter({ level: number, active: boolean, className?: string })` (canvas grid, colours read from `--primary`, `--son`, `--sens`; rows rise toward targets while `active`, fall back when not; static at rest; reduced motion: jump).

- [ ] **Step 1: Write the failing test**: `meterHeights(12, 0.5, 1).length === 12`; every value in `[0, 1]`; same seed → same array; `|mean − level| < 0.15` for levels 0.2, 0.5, 0.9.
- [ ] **Step 2:** `pnpm test` → fails. **Step 3:** implement. **Step 4:** `pnpm test` → passes.
- [ ] **Step 5:** Pack card: bordered surface, meter fills the card background behind the content on hover/focus-within, level = pack credits / max credits; balance header restyled; copy rewritten.
- [ ] **Step 6:** `pnpm typecheck && pnpm lint` → clean.

### Task 8: Navigation and app shell

**Files:**
- Modify: `components/app-shell/app-sidebar.tsx`, `components/app-shell/page-header.tsx`, `app/(auth)/layout.tsx`, `components/auth/auth-form.tsx`, `components/app-shell/system-status.tsx`

- [ ] **Step 1:** Sidebar groups per spec §3 (Films / Sons / Compte / Administration), « Nouveau projet » as a primary button, Profil removed from the list, « Registre public » moved to the footer with `ArrowUpRightIcon`.
- [ ] **Step 2:** Auth layout in two columns (form; ink panel with logo → `/`, one-sentence promise, darija caption); « Retour à l'accueil » link.
- [ ] **Step 3:** `PageHeader` gains optional `title`/`description` rendered as the page heading under the bar (used by list pages).
- [ ] **Step 4:** `pnpm typecheck && pnpm lint` → clean.

### Task 9: Landing page

**Files:**
- Delete content of: `apps/web/app/page.tsx` (move route) → Create: `apps/web/app/(public)/page.tsx`, `apps/web/components/landing/*` (`hero.tsx`, `programme.tsx`, `lanes-demo.tsx`, `commitments.tsx`, `creators.tsx`, `closing.tsx`)

**Interfaces:**
- Consumes: `SlicedWaves` (Task 2), `PublicHeader`/`SiteFooter`/`useOptionalMe` (Task 3).

- [ ] **Step 1:** Remove `app/page.tsx` (two `page.tsx` for `/` would conflict) and add `app/(public)/page.tsx` with `metadata`.
- [ ] **Step 2:** Build sections per spec §2 and the direction contract (`apps/web/.impeccable/surfaces/apps-web-app-public-page-tsx.md`). The lanes demo maps scroll progress of its section to a playhead (one `scroll` listener + rAF, CSS var `--progress`); reduced motion: static at 60 %.
- [ ] **Step 3:** `pnpm typecheck && pnpm lint` → clean.

### Task 10: Copy pass (web and API)

**Files:**
- Modify: every `apps/web/components/**/*.tsx` outside `ui/`, `apps/web/lib/labels.ts`, `apps/web/app/**/page.tsx` metadata; `apps/api/asaru/**` `detail=` strings that expose internals, with their tests.

- [ ] **Step 1:** Read each view, rewrite per spec §6 (no file/module/route names, no « point », short sentences, action labels name the action).
- [ ] **Step 2:** `grep -rn 'detail=' apps/api/asaru` → rewrite internal-leaking messages; update asserting tests.
- [ ] **Step 3:** `pnpm typecheck && pnpm lint && pnpm test`; `python -m pytest -q`; `python -m ruff check asaru scripts tests` → all pass.

### Task 11: Visual pass, verification and docs

**Files:**
- Modify: remaining views' layout polish (projects, library, kit, profile, gains, registry); `.claude/CLAUDE.md` (web section: landing, nav, fonts, motion, date picker); `README.md` if it mentions `/` redirect.

- [ ] **Step 1:** Run the app (`ASARU_FAKE=1` API + `pnpm dev`), capture desktop 1440 and mobile 390 of `/`, `/connexion`, `/projets`, `/credits`, `/registre` with headless Edge; fix what they show in one batch; recapture once.
- [ ] **Step 2:** `impeccable detect --json` on changed web files; fix mechanical findings.
- [ ] **Step 3:** Update CLAUDE.md; final `pnpm typecheck && pnpm lint && pnpm test && pnpm build`.
