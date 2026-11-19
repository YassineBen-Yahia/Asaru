"""Library in the database: extended sound record, team YAML import, search, passport."""

import logging

import yaml

from asaru.core.schemas import LibrarySound, Project
from asaru.core.storage import ProjectPaths
from asaru.export.passport import IssuedLicence, build_passport
from asaru.library.store import consent_label, sound_store
from asaru.modules.base import Context
from asaru.modules.foley.library import load_library, searchable, sound_path
from asaru.modules.foley.module import FoleyModule
from asaru.modules.foley.search import keyword_search


def creator_sound(**kw) -> LibrarySound:
    data = {"id": "souk-attarine", "fichier": "souk-attarine/souk-attarine.wav", "titre": "Souk El Attarine",
            "origine": "createur", "description": "Matinée au souk", "tags": ["souk"], "lieu": "Tunis",
            "auteur": "Hédi", "voix_identifiables": False, "consentement_entrainement": True,
            "sme_fr": "[Brouhaha du souk]", "statut": "publie"}
    return LibrarySound(**{**data, **kw})


def test_seed_is_idempotent(settings):
    store = sound_store(settings)
    store.seed_from_yaml(settings.resolve(settings.paths.library))
    library = load_library(settings)
    assert sorted(library) == ["pas_pierre", "souk_ambiance", "youyous"]
    assert {s.origine for s in library.values()} == {"equipe"}
    assert all(s.statut == "publie" for s in library.values())


def test_seed_marks_missing_team_sound_retire(settings, tmp_path):
    load_library(settings)  # first import: 3 sounds
    path = settings.resolve(settings.paths.library)
    records = yaml.safe_load(path.read_text(encoding="utf-8"))
    path.write_text(yaml.safe_dump(records[:2], allow_unicode=True), encoding="utf-8")
    sound_store(settings).seed_from_yaml(path)
    library = load_library(settings)
    assert library["youyous"].statut == "retire" and library["youyous"].retire_le
    assert library["souk_ambiance"].statut == "publie"


def test_creator_sound_never_overwritten_by_seed(settings):
    store = sound_store(settings)
    store.save(creator_sound(id="youyous", fichier="youyous/youyous.wav"))
    store.seed_from_yaml(settings.resolve(settings.paths.library))
    assert load_library(settings)["youyous"].origine == "createur"


def test_sound_path_by_origin(settings):
    team = load_library(settings)["youyous"]
    assert sound_path(team, settings) == settings.resolve(settings.paths.library_sounds) / "youyous.wav"
    mine = creator_sound()
    assert sound_path(mine, settings) == (settings.resolve(settings.paths.library_uploads)
                                          / "souk-attarine" / "souk-attarine.wav")


def test_foley_ignores_retired(settings, tmp_path):
    store = sound_store(settings)
    youyous = load_library(settings)["youyous"]
    store.save(youyous.model_copy(update={"statut": "retire"}))
    assert "youyous" not in searchable(load_library(settings))

    ctx = Context(project=Project(id="t", source_video="v.mp4", duration_s=10.0),
                  paths=ProjectPaths(tmp_path), settings=settings, logger=logging.getLogger("t"),
                  llm_factory=lambda: None, asr_factory=lambda: None)
    ctx.outputs["sound_analysis"] = {"events": [
        {"start": 1.0, "end": 2.0, "label": "Youyous", "query": "youyous zgharit fete",
         "present_in_audio": False}]}
    points = FoleyModule().run(ctx)
    assert all(c["library_id"] != "youyous" for p in points for c in p.proposal["candidates"])


def test_keyword_search_ranks_a_library_sound_from_the_foley_query():
    souk = creator_sound(tags=["souk", "ambiance", "foule"])
    street = creator_sound(id="rue", titre="Rue calme", tags=["rue"])
    candidates = keyword_search("souk ambiance foule", {souk.id: souk, street.id: street})
    assert candidates[0]["library_id"] == souk.id


def test_consent_label():
    assert consent_label(creator_sound()) == "oui"
    assert consent_label(creator_sound(consentement_entrainement=False)) == "non"
    assert consent_label(creator_sound(consentement_entrainement=False,
                                       consentement_retire_le="2026-11-17T10:00:00+00:00")) \
        == "retiré le 2026-11-17"
    assert consent_label(LibrarySound(id="x", fichier="x.wav", titre="x", sme_fr="[x]")) == "non renseigné"


def test_passport_lists_licence():
    project = Project(id="p", source_video="v.mp4")
    team = LibrarySound(id="youyous", fichier="y.wav", titre="Youyous", sme_fr="[Youyous]", licence="CC0")
    licences = {"souk-attarine": IssuedLicence("LIC-0123456789", False), "youyous": IssuedLicence("LIC-AB", True)}
    passport = build_passport(project, [], [], [(creator_sound(), "pp_001 à 1.00 s"), (team, "pp_002")],
                              {}, {}, licences, "Amel")
    assert passport["projet"]["cineaste"] == "Amel"
    mine, theirs = passport["sons"]
    assert mine["origine"] == "createur"
    assert mine["licence"] == {"id": "LIC-0123456789", "type": "par projet, perpétuelle, non exclusive",
                               "gratuite": False}
    assert "licence_origine" not in mine
    assert mine["sme"] == "écrit par le créateur du son"
    assert theirs["licence"]["id"] == "LIC-AB" and theirs["licence"]["gratuite"] is True
    assert theirs["licence_origine"] == "CC0"
    assert all("consentement_entrainement" not in s for s in passport["sons"])  # a matter between creator and Asaru
    # Exported without billing (pipeline tests): no licence issued, and still no price.
    unbilled = build_passport(project, [], [], [(creator_sound(), "pp_001")], {}, {}, {}, None)
    assert unbilled["sons"][0]["licence"] is None and unbilled["projet"]["cineaste"] is None
