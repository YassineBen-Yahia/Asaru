# Tunisia Visual Culture v2: SigLIP2 concept detection

Tests whether a local SigLIP2 model, with one cut-off per concept, finds the 18 concepts of
`../tunisia_visual_culture_v1/cultural_detection_guide.json` better than the guided Qwen run.
The application uses the zero-shot setting (prompts + per-concept thresholds, copied to `apps/api/data/vision/concepts.json`) beside the vision model in `sound_analysis`.

**Test set:** the 26 real source photos of v1 (never the derived views), scored by the same rule as Qwen. Only
concepts labelled visible or negative on an image count. The Qwen baseline is read from
`../tunisia_visual_culture_v1/qwen_guided_results_40.json`, which covers all 26 source photos.

## Steps (from `apps/api`)

```bash
uv sync --extra dev --extra vision-local [other extras you use]     # torch (CPU on Windows), transformers, scikit-learn
python scripts/fetch_vision_models.py                               # SigLIP2 base, ~1.5 GB, one progress line per 5 %

# Step 1: no training (text prompts in prompts.json), cut-offs by leave-one-photo-out on the 26 photos
python scripts/eval_siglip_concepts.py zero-shot

# Step 2: the large test (~300 photos, every one judged unseen)
python scripts/fetch_commons_concepts.py --per-concept 14 --decoys-per-query 3 --out validation/tunisia_visual_culture_v2/pool
python scripts/review_concepts.py --dir validation/tunisia_visual_culture_v2/pool   # pool/review.html, ~2 h by hand
python scripts/eval_siglip_concepts.py cv                           # refuses unreviewed drafts

# Optional: Qwen on a random sample of 60 reviewed pool photos (Groq quota: about a day on a free key)
python scripts/eval_siglip_concepts.py qwen-sample                  # writes qwen_sample/, prints the Qwen command
python scripts/eval_tunisian_vision_guide.py validation/tunisia_visual_culture_v2/qwen_sample validation/tunisia_visual_culture_v2/results/qwen_sample_results.json
python scripts/eval_siglip_concepts.py cv                           # re-run: adds Qwen vs SigLIP2 on the same 60
```

`cv` splits the pool into 5 folds, keeping each source photo's images in the same fold. Each fold is judged by:

- the zero-shot scores, with cut-offs from the other folds;
- a classifier trained and calibrated on the other folds only.

Every photo is therefore scored once, unseen. Both methods are then fitted on the whole pool and scored on the 26
v1 photos as an extra check. Reviewed pool photos are fully labelled (every unticked concept is absent), so all 18
concepts are scored on each one, stricter than the v1 scoring. (`trained` does the same with a separate `train/`
folder and only the 26 v1 photos as the test.)

Results are written to `results/siglip_<mode>.json`: totals, 95 % bootstrap interval, per-concept counts, the
cut-offs, every image's scores, and the Qwen baseline on the same photos. Embeddings are cached in
`apps/api/.cache/` (git-ignored).

## Files

- `prompts.json`: 3 English prompts per concept, written from the guide's visible cues.
- `sources.json`: the Commons searches per concept, plus decoys (look-alikes that are *not* the concept).
- `train/`: training drafts and their labels (`label_status: a_verifier` until reviewed). Training only, never a
  test. `fetch_commons_concepts.py` skips any source page of v1 and any near-duplicate (perceptual hash) of its 40
  images.

## Limits

These hold for every result produced here:

- 26 photos: read the interval, not only the number.
- In zero-shot mode the cut-offs come from the other 25 test photos (leave-one-out). That is indicative, not a
  held-out score.
- Commons photos may be in SigLIP2's training data (not checked).
- Tourist photos are not film keyframes.

The `--allow-unreviewed` run only checks that the code runs end to end. Its numbers must never be reported: an
unreviewed draft takes every unticked concept as absent, which is often false.
