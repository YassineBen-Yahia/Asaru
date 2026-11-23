# Validation data register

`datasets.json` records the license and acquisition decision for every external source.
`measurements.json` holds only reproducible measurements against retained, approved transcripts and independently annotated visual events.

## ASR — 20 approved LinTO clips

| Candidate | WER | CER | Mean latency/clip | Execution |
|---|---:|---:|---:|---|
| Groq `whisper-large-v3` | 0.3842 | 0.1327 | 0.790 s | cloud |
| Groq `whisper-large-v3-turbo` | 0.3889 | 0.1176 | 0.547 s | cloud |
| Monta `whisperX-tunisian` | **0.0403** | **0.0183** | 25.855 s | local CPU int8 |

Monta is the active **prototype trial** because it is dramatically more accurate on this benchmark and keeps source audio local. It is not an evidence-backed general winner yet: its training data may overlap LinTO, the benchmark contains only 20 Arabic-script clips, and this Windows installation did not use CUDA (GPU utilisation was 0%). The next required evidence is a held-out, user-reviewed Tunisian set with French/Arabic code-switching, different speakers and different recording conditions.

The older Groq paired-bootstrap comparison remains in `asr_comparison.json`; it compares only Groq v3 and Turbo. The current override is recorded in `measurements.json` and generated into `selection.json` for auditability.

### ASR — derja.ninja, 1 h of read sentences (internal, unreviewed)

`derja_ninja_eval_v1/`: a seeded sample of 1,300 unique clips (`scripts/acquire_derja_ninja_eval.py`) of the 10,160 example sentences scraped by [derja_ninja_scraper](https://github.com/ArmelVidali/derja_ninja_scraper). The first 290 clips (1.00 h) were run on the Monta checkpoint (local GPU, float16): `asr_results_monta_1h.json`.

| Candidate | WER | CER | Exact (WER 0) | Mean latency / mean clip | Execution |
|---|---:|---:|---:|---:|---|
| Monta `whisperX-tunisian` | 0.3019 (median 0.268) | 0.0939 (median 0.067) | 65 / 290 | 12.1 s / 12.4 s | local GPU float16 |

How to read it:
- **Best-window scoring** (`--best-window`): each recording reads an entry number, the headword three times, then the sentence twice; the reference is one reading. The score is that of the run of output words that best matches the reference, so it is **optimistic** (best of two readings). Scored on the whole clip, WER is 3.8, which says nothing about the model.
- **References are unreviewed** (`source_unreviewed`): they are the site's, often with diacritics and spelling choices (برشة / برشا, ة / ه, 100 / مية) that count as word errors. CER is the better guide here; WER mixes recognition and spelling.
- **Different from LinTO, not film-like**: new speakers and recording setups (8–48 kHz), but short read sentences, Arabic script only, no French switching. Possible overlap with the model's training data is unknown.
- **Not in `measurements.json`**: that file holds only approved references. The rights to this source are unconfirmed (`datasets.json`), so the audio stays git-ignored.

### ASR comparison protocol

- **Same material:** each candidate transcribes the same 20 approved audio clips from `linto_eval_v1/manifest.json`.
- **Reference:** the retained human transcript for each clip is the ground truth.
- **Measures:** WER is the proportion of word edits; CER is the proportion of character edits. Lower is better. Mean latency is measured per clip and is not mixed into the accuracy score.
- **Current scope:** all 20 reference transcripts use Arabic script. The result does **not** establish performance for Latin Tunisian (`3arbi`), French/Derja switching, noisy recordings, or new speakers.
- **Selection rule:** a normal selection requires at least two eligible candidates measured on a held-out set. A candidate whose training overlap is unknown is retained in the ranking but marked ineligible. The Monta choice is therefore a deliberate product trial, not an automatic winner.

## Vision — Tunisia Visual Culture collection
The new collection contains 40 labelled images: 26 independent source photos. The evaluator scores only concepts explicitly labelled as visible or negative, and reports results on independent photos separately so that derived variants cannot inflate the score.

The guided Qwen run is `tunisia_visual_culture_v1/qwen_guided_results_40.json`: 34 of the 40 images, all 26 independent source photos included (the 6 missing images are derived variants). On the 26 source photos Qwen scored **precision 1.00, recall 0.56** (22 of 39 labelled concepts, no false positive). The earlier 8-image starter run (`qwen_guided_results.json`, 0.75 / 0.75) is kept for history.

**Vision + SigLIP2 (current setting).** SigLIP2 (`google/siglip2-base-patch16-224`, local CPU) scores the 18 guide concepts from text prompts (`tunisia_visual_culture_v2/prompts.json`), with one threshold per concept chosen for precision ≥ 0.9; each photo is judged with thresholds computed on the other 25. On the same 26 source photos and the same scoring:

| Setting | Precision | Recall | F1 |
|---|---|---|---|
| **Qwen + SigLIP2** (a concept counts when either finds it) | **0.97** | **0.77** | **0.86** |
| SigLIP2 alone | 0.97 | 0.74 | 0.84 |
| Qwen alone | 1.00 | 0.56 | 0.72 |

Results and scripts: `tunisia_visual_culture_v2/` (README there). The application's thresholds are in `apps/api/data/vision/concepts.json`. A small local vision model (`qwen3-vl:4b` on Ollama) given the same guide named almost no concept and is not used.

These results are encouraging for a prototype in which the creator reviews every suggestion before accepting it. However, they are not yet sufficient to justify automatic cultural labelling. The model still produces false positives and misses some relevant concepts, making human verification necessary.

Qwen remains the active vision model for free descriptions (it is the only accessible Groq vision candidate following the retirement of Llama Scout); SigLIP2 works beside it for the listed concepts. A second measured candidate is still required before `selection.json` can select a vision-model winner.

### Vision comparison protocol

- **Same prompt and guide:** every candidate receives the same detection guide and the same 40-image manifest.
- **Scoring:** a prediction counts only when it matches a concept explicitly marked `visible` or `negative` in the label. Unlabelled concepts are ignored rather than treated as errors, because the labels are not a closed list of everything in an image.
- **Reported measures:** precision (how often a reported labelled concept is correct), recall (how many labelled visible concepts are found), F1 (their balance), and latency. Higher precision/recall/F1 is better; lower latency is better.
- **Leakage protection:** the 26 original photos are reported separately from the 14 derived variants. The independent-photo score is the decision-quality score; variants only diagnose robustness.
- **Selection rule:** at least two fully scored, eligible candidates are required. A smoke test, an incomplete run, or one candidate cannot justify the label “best”.

Run `uv run python scripts/select_models.py validation/measurements.json validation/selection.json` after each benchmark run. A `null` selection means there are fewer than two measured candidates for that capability.
