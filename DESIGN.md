# Design

The visual system of Asaru as built (`apps/web`). Tokens live in `apps/web/app/globals.css`; this file says what they
are for. Product truth is in `PRODUCT.md`.

## World

A projection room and an editing table. The **stage** is ink (the video, the landing hero, the auth panel, the
commitments band): dark in both themes, because a film is watched in the dark. Everything around it is **paper**: calm
working surfaces where the user decides. Color is spent on meaning, not decoration.

## Color

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--background` | `#FCFBF8` | ink `#1A1D1C` | content panes |
| `--sidebar` | paper `#F4F0E8` | `#151817` | chrome |
| `--stage` | `#151817`-ish ink | darker ink | video, hero, auth panel, commitments |
| `--primary` | teal `#2E6F6A` | light teal `#5FA8A0` | actions, the playhead, progress fills, timecodes on the landing |
| `--son` / `--son-soft` | Sidi Bou Saïd blue `#2D5D8E` | `#86AEDD` | **only** the Son point type |
| `--sens` / `--sens-soft` | saffron ochre `#94600F` | `#E2A752` | **only** the Sens point type and cultural notes |
| `--destructive` | brick `#B4442F` | `#E5806C` | errors, irreversible actions |

On the ink stage, text is paper `#F4F0E8` (75 % for body), accents use the dark-theme values (light teal, `#86AEDD`,
`#E2A752`) whatever the theme. Every text/background pair is ≥ 4.5:1. Selection and caret are teal.

## Type

- **Interface:** Saans when installed (`local()` only: the web licence is not bought), else **Onest** via `next/font`.
  Display sizes use weight 600 and negative tracking (`-0.035em` at hero size, never below `-0.04em`).
- **Data:** Geist Mono (`font-mono`) for timecodes, fingerprints, identifiers, SME lines in tables. Never as decoration.
- **Darija:** IBM Plex Sans Arabic, `dir="rtl" lang="ar"`.
- Scale: page titles `text-2xl`/`text-3xl`; landing display `clamp(2.75rem, 7vw, 5.75rem)`; body 14 px in the app,
  16–18 px on the landing. Headings balance, paragraphs `pretty`.

## Components

- shadcn/ui (radix, nova), radius `0.5rem`. Cards are for real objects (a pack, a fragment of interface, a passport),
  never as page structure; sections are separated by hairline rules.
- **Motion** (`components/motion/`, all honour `prefers-reduced-motion`): `SlicedWaves` (landing hero only),
  `CallChip` (anything that processes: uploads, analysis steps, export), `ThoughtLine` (the analysis heading),
  `ElasticSlider` (volumes, audio position), `PixelMeter` (pack cards). One authored motion per surface; no scattered
  entrance animations.
- **Audio:** `AudioPlayer` (play/pause, elastic position, mono time) everywhere a sound is heard.
- **Dates:** `DatePicker` (French calendar in a popover, presets when useful).
- Subtitles shown as subtitles: white on a black box, centered, the cultural note in ochre above.

## Voice

French, vouvoiement, from Asaru to its users. Short sentences, actions named by what they do, errors that say what
happened and what to do. No internal names (files, modules, routes, fields), no « point ». Never more than is true:
examples are labelled « Exemple », unmeasured is « non mesuré ».
