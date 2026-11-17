import pytest

from asaru.core.pipeline import DependencyError, build_registry, describe_additions, resolve

SOUND = {"sound_analysis", "foley"}


@pytest.fixture(scope="module")
def registry():
    return build_registry()


def test_culture_pulls_subtitles_chain(registry):
    order, added = resolve(["culture"], registry)
    assert order == ["prepare", "transcription", "subtitles", "culture"]
    assert {a.module: a.required_by for a in added} == {
        "subtitles": "culture", "transcription": "subtitles", "prepare": "transcription"}
    msgs = describe_additions(added)
    assert any("« subtitles » ajouté automatiquement : requis par « culture »" in m for m in msgs)


def test_subtitles_culture_never_runs_sound_modules(registry):
    order, _ = resolve(["subtitles", "culture"], registry)
    assert not SOUND & set(order)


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
@pytest.mark.parametrize("bad", [["prepare"], ["sound_analysis"], ["sme"], ["inconnu"], []])
def test_internal_or_unknown_modules_are_refused(registry, bad):
    with pytest.raises(DependencyError):
        resolve(bad, registry)
