import pytest

from asaru.core.pipeline import DependencyError, build_registry, describe_additions, resolve


@pytest.fixture(scope="module")
def registry():
    return build_registry()


def test_culture_needs_the_transcript_and_the_scene_analysis_not_the_subtitles(registry):
    order, added = resolve(["culture"], registry)
    assert order == ["prepare", "transcription", "sound_analysis", "culture"]
    assert "subtitles" not in order
    assert {a.module: a.required_by for a in added} == {
        "transcription": "culture", "prepare": "transcription", "sound_analysis": "culture",
    }
    msgs = describe_additions(added)
    assert any("« transcription » ajouté automatiquement : requis par « culture »" in m for m in msgs)


def test_subtitles_and_culture_are_siblings_sharing_one_transcription(registry):
    assert registry["subtitles"].requires == ["transcription"]
    assert registry["culture"].requires == ["transcription", "sound_analysis"]
    order, added = resolve(["subtitles", "culture"], registry)
    assert order.count("transcription") == 1
    assert order.index("transcription") < order.index("subtitles")
    assert order.index("transcription") < order.index("culture")
    assert {a.module for a in added} == {"transcription", "prepare", "sound_analysis"}


def test_subtitles_culture_runs_the_scene_analysis_but_never_foley(registry):
    """Culture notes use the scene evidence; no foley module means no sound is ever proposed or mixed."""
    order, _ = resolve(["subtitles", "culture"], registry)
    assert "sound_analysis" in order and "foley" not in order


def test_foley_requires_sound_analysis(registry):
    order, added = resolve(["foley"], registry)
    assert order == ["prepare", "sound_analysis", "foley"]
    assert "transcription" not in order
    assert {a.module for a in added} == {"prepare", "sound_analysis"}


def test_order_is_independent_of_input_order(registry):
    a, _ = resolve(["culture", "foley", "subtitles"], registry)
    b, _ = resolve(["subtitles", "foley", "culture"], registry)
    assert a == b
    assert a.index("prepare") == 0
    assert len(a) == len(set(a))


def test_selected_module_is_not_reported_as_added(registry):
    _, added = resolve(["subtitles", "culture"], registry)
    assert "subtitles" not in {a.module for a in added}


# « sme » n'est plus un module : l'accès passe par le SME obligatoire de chaque son de la bibliothèque.
@pytest.mark.parametrize("bad", [["prepare"], ["sound_analysis"], ["sme"], ["inconnu"]])
def test_internal_or_unknown_modules_are_refused(registry, bad):
    with pytest.raises(DependencyError):
        resolve(bad, registry)


def test_no_module_is_allowed_import_without_analysis(registry):
    assert resolve([], registry) == ([], [])
