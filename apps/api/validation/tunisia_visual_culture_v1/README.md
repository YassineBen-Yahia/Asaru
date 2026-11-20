# Tunisia Visual Culture Dataset

Forty Tunisia-related images for conservative cultural-scene detection:

- 26 real source photographs curated from Wikimedia Commons, each with its source page and licence in `labels.json`.
- 14 explicitly marked, resized source-derived training views. They inherit the original photograph's licence and are not presented as independent scenes.

- `images/`: 40 image files.
- `labels.json`: image-level visible-concept labels, attribution, licence and derivation metadata.
- `cultural_detection_guide.json`: reusable concept definitions, evidence thresholds, common confusions, possible sounds and non-inference rules.
- `contact_sheet_40.jpg`: a visual inventory for rapid review.

Use the labels as visual ground truth only. A location in source metadata must not be treated as something the vision model inferred from pixels.
