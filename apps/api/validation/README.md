# Validation data register

`datasets.json` records the license and acquisition decision for every external source.
`measurements.json` is intentionally empty until ASR output is measured against retained human transcripts and vision/sound events are independently annotated.

Run `uv run python scripts/select_models.py validation/measurements.json validation/selection.json` after each benchmark run. A `null` selection is correct evidence that a model has not yet been validated.
