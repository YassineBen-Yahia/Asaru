from asaru.core.config import load_settings


def test_registre_defaults():
    s = load_settings()
    assert s.registre.embargo_initial_mois == 12
    assert s.registre.embargo_renouvellement_mois == 6
    assert s.registre.embargo_plafond_mois == 24
    assert s.registre.declaration_periode_mois == 12
    assert s.registre.fenetre_action_jours == 60
    assert s.registre.public_base_url == "http://localhost:3000"
