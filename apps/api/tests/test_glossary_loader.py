"""Chargement du glossaire : dossier + manifeste, référentiel/détection, doublons, données réelles."""

import pytest
import yaml

from asaru.core.config import load_settings
from asaru.modules.culture.glossary import load_glossary


def entry(i, forme="mot"):
    return {"id": i, "formes": [forme], "type": "expression", "note_courte": "n", "note_longue": "N",
            "valide_par": None, "statut": "brouillon", "source": "test"}


def write(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(entries, allow_unicode=True, sort_keys=False), encoding="utf-8")


def make_dir(tmp_path, items, files):
    for rel, entries in files.items():
        write(tmp_path / rel, entries)
    (tmp_path / "index.yaml").write_text(yaml.safe_dump({"version": 1, "fichiers": items}), encoding="utf-8")
    return tmp_path


def test_a_single_yaml_file_is_still_accepted(tmp_path):
    write(tmp_path / "g.yaml", [entry("a"), entry("b")])
    assert [e.id for e in load_glossary(tmp_path / "g.yaml")] == ["a", "b"]


def test_missing_path_gives_an_empty_glossary(tmp_path):
    assert load_glossary(tmp_path / "absent") == []


def test_manifest_splits_detection_from_reference(tmp_path):
    d = make_dir(tmp_path,
                 [{"chemin": "a.yaml", "detection": True}, {"chemin": "sub/b.yaml", "detection": False},
                  {"chemin": "c.yaml", "actif": False}],
                 {"a.yaml": [entry("a")], "sub/b.yaml": [entry("b")], "c.yaml": [entry("c")]})
    assert [e.id for e in load_glossary(d)] == ["a"]                       # recherche dans les répliques
    assert [e.id for e in load_glossary(d, tout=True)] == ["a", "b"]       # retrouver par identifiant ; c est inactif


def test_without_manifest_every_file_is_loaded_and_searched(tmp_path):
    write(tmp_path / "a.yaml", [entry("a")])
    write(tmp_path / "x" / "b.yaml", [entry("b")])
    assert {e.id for e in load_glossary(tmp_path)} == {"a", "b"}


def test_duplicate_id_across_files_is_refused(tmp_path):
    d = make_dir(tmp_path, [{"chemin": "a.yaml"}, {"chemin": "b.yaml"}],
                 {"a.yaml": [entry("meme")], "b.yaml": [entry("meme")]})
    with pytest.raises(ValueError, match="meme"):
        load_glossary(d)


def test_manifest_naming_a_missing_file_fails_clearly(tmp_path):
    d = make_dir(tmp_path, [{"chemin": "absent.yaml"}], {})
    with pytest.raises(FileNotFoundError, match="absent.yaml"):
        load_glossary(d)


def test_cache_follows_file_changes(tmp_path):
    f = tmp_path / "g.yaml"
    write(f, [entry("a")])
    assert [e.id for e in load_glossary(f)] == ["a"]
    write(f, [entry("a"), entry("b", "autre mot plus long")])  # taille différente : le cache est invalidé
    assert [e.id for e in load_glossary(f)] == ["a", "b"]


def test_project_glossary_is_a_valid_union_of_the_old_and_new_bases():
    s = load_settings()
    detection = load_glossary(s.resolve(s.paths.glossary))
    everything = {e.id: e for e in load_glossary(s.resolve(s.paths.glossary), tout=True)}
    assert len(everything) > len(detection) > 500
    # les 45 entrées de l'ancien tn_culture.yaml sont toujours là (brik : même id dans la nouvelle base)
    for old in ("yaatik_essaha", "ftour", "kharja_sidi_bou_said", "zgharit", "chechia", "bismillah", "inchallah",
                "brik", "saha", "adhan", "tp001_min_kthret_er_ryes_teghreq_es_sfina"):
        assert old in everything, old
    # les grands référentiels ne sont pas cherchés dans les répliques (faux positifs sur des mots courants)
    searched = {e.id for e in detection}
    assert {e.type for e in everything.values()} >= {"lieu", "personnalite", "proverbe", "expression"}
    assert not any(i.startswith(("sector_", "delegation_", "municipality_")) for i in searched)
    assert not any(e.type == "personnalite" for e in detection)
    # aucune entrée n'est présentée comme validée sans relecteur
    assert all(e.statut == "brouillon" and e.valide_par is None for e in everything.values())
    # les notes courtes tiennent sous un sous-titre
    assert all(len(e.note_courte) <= s.culture.note_short_max for e in detection), \
        [e.id for e in detection if len(e.note_courte) > s.culture.note_short_max]
