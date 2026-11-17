"""Réglages des crédits, packs et sessions (config/settings.yaml)."""

import pytest
from pydantic import ValidationError

from asaru.core import config, pipeline
from asaru.core.config import BillingCfg, load_settings


def test_selectable_modules_mirror_the_pipeline():
    assert set(pipeline.SELECTABLE) == config.SELECTABLE_MODULES


def test_defaults_match_settings_yaml():
    b = load_settings().billing
    assert [p.id for p in b.packs] == ["hobbyist", "indie", "studio"]
    hobbyist = b.pack("hobbyist")
    assert hobbyist.credits == 50
    assert hobbyist.prix == 0
    assert hobbyist.offert_a_l_inscription
    assert b.signup_pack.id == "hobbyist"
    assert b.pack("inconnu") is None
    assert b.analyse_par_minute == {"subtitles": 3, "culture": 2, "foley": 2}
    assert b.frais_export == 5
    assert b.commission == 0.10
    assert b.commission_consentement == 0.05
    assert b.gains.seuil_retrait == 100
    assert b.gains.retention_jours == 14
    assert load_settings().auth.session_jours == 30
    assert load_settings().auth.cookie_secure is False


def _packs(*offerts: bool) -> list[dict]:
    return [
        {"id": f"p{i}", "nom": f"P{i}", "prix": 0 if i == 0 else 30, "credits": 50 if i == 0 else 400,
         "offert_a_l_inscription": offert}
        for i, offert in enumerate(offerts)
    ]


def test_exactly_one_signup_pack():
    with pytest.raises(ValidationError):
        BillingCfg.model_validate({"packs": _packs(True, True)})
    with pytest.raises(ValidationError):
        BillingCfg.model_validate({"packs": _packs(False, False)})
    assert BillingCfg.model_validate({"packs": _packs(True, False)}).signup_pack.id == "p0"


def test_conversion_rate_below_cheapest_paid_credit():
    packs = [
        {"id": "hobbyist", "nom": "Hobbyist", "prix": 0, "credits": 50, "offert_a_l_inscription": True},
        {"id": "indie", "nom": "Indie", "prix": 30, "credits": 400},
    ]
    with pytest.raises(ValidationError, match="taux de conversion"):
        BillingCfg.model_validate({"packs": packs, "gains": {"taux_conversion": 0.08}})
    # strictement inférieur : 0.075 exactement est refusé aussi
    with pytest.raises(ValidationError, match="taux de conversion"):
        BillingCfg.model_validate({"packs": packs, "gains": {"taux_conversion": 0.075}})
    assert BillingCfg.model_validate({"packs": packs, "gains": {"taux_conversion": 0.05}})
