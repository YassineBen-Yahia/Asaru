"""One description per keyframe, whatever layout the vision model answers in (core/vision.py)."""

from asaru.core import workers
from asaru.core.cache import DiskCache
from asaru.core.config import load_settings
from asaru.core.vision import describe_prompt, make_vision, split_descriptions

# The answer Groq actually gave for two keyframes on 2026-11-23: preamble, bold headings, bullets.
MARKDOWN_ANSWER = """Voici la description factuelle des images pour identifier les sons d'ambiance manquants :

**Image 1**
*   Une ruelle pavée étroite bordée de murs en pierre et de portes en bois sculpté.
*   Gros plan sur une porte en bois massif richement décorée de motifs géométriques.

**Image 2**
*   Une cour intérieure blanche et déserte sous un ciel bleu intense.
*   Vue d'une minaret blanc et d'un bâtiment à arches dans un espace ouvert.
"""


def test_bold_headings_with_bullets_give_one_description_per_image():
    first, second = split_descriptions(MARKDOWN_ANSWER, 2)
    assert first.startswith("Une ruelle pavée") and "porte en bois massif" in first
    assert "cour intérieure" in second and "minaret" in second
    assert "ruelle" not in second and "**" not in first + second


def test_numbered_lines_titles_and_plain_lines():
    three = ["Une rue.", "Un souk.", "Une plage."]
    assert split_descriptions("1. Une rue.\n2) Un souk.\n3. Une plage.", 3) == three
    # « 3 - » is not a marker, but there are exactly 3 lines: one per image, known numbers dropped.
    assert split_descriptions("1. Une rue.\n2) Un souk.\n3 - Une plage.", 3) == ["Une rue.", "Un souk.",
                                                                                "3 - Une plage."]
    assert split_descriptions("### Image 1 : Une rue.\n### Image 2 : Un souk.", 2) == ["Une rue.", "Un souk."]
    plain = "Voici :\nUne rue animée.\nUn souk couvert."
    assert split_descriptions(plain, 2) == ["Une rue animée.", "Un souk couvert."]
    # A description that starts with a number is not taken for a marker.
    assert split_descriptions("1. 2 voitures passent.\n2. Un souk.", 2) == ["2 voitures passent.", "Un souk."]


def test_an_answer_that_cannot_be_split_is_refused():
    assert split_descriptions("Une scène de rue et un souk, sans séparation claire.", 2) is None
    assert split_descriptions("1. Une rue.", 2) is None  # image 2 missing
    assert split_descriptions("", 2) is None
    assert split_descriptions("**Image 1**\nUne rue.", 1) == ["Une rue."]


def test_the_prompt_asks_for_numbered_lines():
    assert "exactement 3 lignes numérotées" in describe_prompt(3)
    assert "phrase seule" in describe_prompt(1)


class Reply:
    def __init__(self, content):
        self.content = content

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


def test_an_unsplittable_answer_is_asked_again_one_image_at_a_time(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    asked = []

    def post(settings, provider, role, path, body, headers, wait_on_rate_limit=True, **_):
        images = [part for part in body["messages"][0]["content"] if part["type"] == "image_url"]
        asked.append(len(images))
        if len(images) > 1:
            return Reply("Une rue et un souk, mélangés dans une seule phrase.")
        return Reply(f"**Image 1**\nDescription {len(asked)}.")

    monkeypatch.setattr(workers, "post", post)
    settings = load_settings()
    settings.providers.vision = "groq"
    settings.fallback.provider = "off"
    for name in ("a.jpg", "b.jpg"):
        (tmp_path / name).write_bytes(name.encode())
    vision = make_vision(settings, DiskCache(None))
    assert vision.describe([tmp_path / "a.jpg", tmp_path / "b.jpg"]) == ["Description 2.", "Description 3."]
    assert asked == [2, 1, 1]
