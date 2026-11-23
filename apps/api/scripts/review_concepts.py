"""Build a local page to check the training drafts: every concept, on every image.

Usage (from apps/api):
    python scripts/review_concepts.py [--dir validation/tunisia_visual_culture_v2/train]

Writes <dir>/review.html; open it in a browser (it reads the images next to it, nothing is sent anywhere). For each
image tick what is visible, tick « relue » once every concept was looked at, then « Télécharger labels.json » and put
the downloaded file in place of <dir>/labels.json. A reviewed image gets `fully_labelled: true` and
`label_status: verifie`: every concept left unticked is then taken as absent, so only mark it reviewed when sure.
An image to drop (not a real photo, people's faces as the subject, wrong licence) gets « exclure ».
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

API = Path(__file__).resolve().parents[1]
V1 = API / "validation" / "tunisia_visual_culture_v1"
V2 = API / "validation" / "tunisia_visual_culture_v2"

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Relecture des concepts</title>
<style>
body{{font:14px system-ui,sans-serif;margin:16px;background:#fafaf7;color:#1b1b1b}}
.card{{display:grid;grid-template-columns:320px 1fr;gap:16px;border-bottom:1px solid #ddd;padding:12px 0}}
.card.done{{background:#eef7f1}} .card.out{{opacity:.45}}
img{{max-width:320px;max-height:240px}} label{{display:inline-block;margin:2px 10px 2px 0;white-space:nowrap}}
.meta{{color:#666;font-size:12px}} header{{position:sticky;top:0;background:#fafaf7;padding:8px 0;z-index:1}}
button{{font:inherit;padding:6px 12px}}
</style></head><body>
<header><b>{count} images</b> · <span id="progress"></span> ·
<button onclick="download()">Télécharger labels.json</button></header>
<div id="cards"></div>
<script>
const data = {data};
const concepts = {concepts};
const cards = document.getElementById('cards');
function render() {{
  cards.innerHTML = '';
  data.items.forEach((item, i) => {{
    const div = document.createElement('div');
    div.className = 'card' + (item.label_status === 'verifie' ? ' done' : '') + (item.exclude ? ' out' : '');
    const boxes = concepts.map(c => `<label><input type="checkbox" data-i="${{i}}" data-c="${{c}}"
      ${{item.visible_concepts.includes(c) ? 'checked' : ''}}> ${{c}}</label>`).join('');
    div.innerHTML = `<img loading="lazy" src="${{item.image}}"><div>
      <div class="meta">${{item.found_for}} · « ${{item.query}} » · ${{item.license}} ·
        <a href="${{item.source_page}}" target="_blank">source</a></div>${{boxes}}<br>
      <label><input type="checkbox" data-i="${{i}}" data-k="done" ${{item.label_status === 'verifie' ? 'checked' : ''}}>
        <b>relue</b></label>
      <label><input type="checkbox" data-i="${{i}}" data-k="exclude" ${{item.exclude ? 'checked' : ''}}> exclure</label>
    </div>`;
    cards.appendChild(div);
  }});
  progress();
}}
function progress() {{
  const done = data.items.filter(x => x.label_status === 'verifie').length;
  const out = data.items.filter(x => x.exclude).length;
  document.getElementById('progress').textContent = `${{done}} relue(s), ${{out}} exclue(s)`;
}}
cards.addEventListener('change', e => {{
  const box = e.target, item = data.items[+box.dataset.i];
  if (box.dataset.c) {{
    const set = new Set(item.visible_concepts);
    box.checked ? set.add(box.dataset.c) : set.delete(box.dataset.c);
    item.visible_concepts = concepts.filter(c => set.has(c));
  }} else if (box.dataset.k === 'done') {{
    item.label_status = box.checked ? 'verifie' : 'a_verifier';
    item.fully_labelled = box.checked;
    box.closest('.card').classList.toggle('done', box.checked);
  }} else {{
    item.exclude = box.checked;
    box.closest('.card').classList.toggle('out', box.checked);
  }}
  progress();
}});
function download() {{
  const out = {{...data, items: data.items.filter(x => !x.exclude)}};
  const blob = new Blob([JSON.stringify(out, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = 'labels.json'; a.click();
}}
render();
</script></body></html>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=V2 / "train")
    args = parser.parse_args()
    labels = json.loads((args.dir / "labels.json").read_text(encoding="utf-8"))
    concepts = list(json.loads((V1 / "cultural_detection_guide.json").read_text(encoding="utf-8"))["concepts"])
    # Embedded as JSON inside <script>: escape "</" so a title cannot close the tag.
    data = json.dumps(labels, ensure_ascii=False).replace("</", "<\\/")
    page = PAGE.format(count=len(labels["items"]), data=data, concepts=json.dumps(concepts))
    out = args.dir / "review.html"
    out.write_text(page, encoding="utf-8")
    print(f"Ouvrez {out} dans un navigateur ({html.escape(str(len(labels['items'])))} images).")


if __name__ == "__main__":
    main()
