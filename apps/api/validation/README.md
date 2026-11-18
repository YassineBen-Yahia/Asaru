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

### ASR comparison protocol

- **Same material:** each candidate transcribes the same 20 approved audio clips from `linto_eval_v1/manifest.json`.
- **Reference:** the retained human transcript for each clip is the ground truth.
- **Measures:** WER is the proportion of word edits; CER is the proportion of character edits. Lower is better. Mean latency is measured per clip and is not mixed into the accuracy score.
- **Current scope:** all 20 reference transcripts use Arabic script. The result does **not** establish performance for Latin Tunisian (`3arbi`), French/Derja switching, noisy recordings, or new speakers.
- **Selection rule:** a normal selection requires at least two eligible candidates measured on a held-out set. A candidate whose training overlap is unknown is retained in the ranking but marked ineligible. The Monta choice is therefore a deliberate product trial, not an automatic winner.

## Vision — Tunisia Visual Culture collection

The new collection contains 40 labelled images: 26 independent source photos and 14 explicit source-derived variants. The evaluator scores only concepts explicitly labelled visible or negative, and reports independent photos separately so variants cannot inflate a score.

The available guided check covers only 8 images: Qwen obtained precision 0.75 and recall 0.75 (6 correct concepts, 2 false positives and 2 missed concepts), with a mean latency of 19.044 s per image. This is encouraging for a prototype in which the creator reviews every suggestion: roughly three reported concepts out of four are correct, and roughly three annotated concepts out of four are found. It is not reliable enough for automatic cultural labelling, nor is the sample large enough to call the model best; one image changes either score substantially.

The Qwen 40-image run is currently **pending** because Groq applied a temporary quota delay. Qwen remains the active prototype vision model because it is the only accessible Groq vision candidate after Llama Scout was retired; it has also passed a one-image smoke test. A complete scored run on the 26 independent photos, followed by at least one second measured candidate, is required before `selection.json` may select a vision winner. A useful production target is at least 0.85–0.90 precision and recall on an independent, wider collection.

### Vision comparison protocol

- **Same prompt and guide:** every candidate receives the same detection guide and the same 40-image manifest.
- **Scoring:** a prediction counts only when it matches a concept explicitly marked `visible` or `negative` in the label. Unlabelled concepts are ignored rather than treated as errors, because the labels are not a closed list of everything in an image.
- **Reported measures:** precision (how often a reported labelled concept is correct), recall (how many labelled visible concepts are found), F1 (their balance), and latency. Higher precision/recall/F1 is better; lower latency is better.
- **Leakage protection:** the 26 original photos are reported separately from the 14 derived variants. The independent-photo score is the decision-quality score; variants only diagnose robustness.
- **Selection rule:** at least two fully scored, eligible candidates are required. A smoke test, an incomplete run, or one candidate cannot justify the label “best”.

Run `uv run python scripts/select_models.py validation/measurements.json validation/selection.json` after each benchmark run. A `null` selection means there are fewer than two measured candidates for that capability.
