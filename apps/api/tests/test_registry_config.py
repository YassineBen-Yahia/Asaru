from asaru.core.config import load_settings


def test_registre_defaults():
    s = load_settings()
    assert s.registre.embargo_max_annees == 3
    assert s.registre.public_base_url == "http://localhost:3000"
