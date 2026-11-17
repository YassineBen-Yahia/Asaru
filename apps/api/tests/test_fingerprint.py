from hashlib import sha256

import pytest

from asaru.export.fingerprint import kit_fingerprint


def _kit(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"x")
    (tmp_path / "b.txt").write_bytes(b"y")
    return tmp_path


def test_fingerprint_values(tmp_path):
    out = kit_fingerprint(_kit(tmp_path), ["a.txt", "b.txt"])
    ha, hb = sha256(b"x").hexdigest(), sha256(b"y").hexdigest()
    assert out["algorithme"] == "sha256"
    assert out["fichiers"] == {"a.txt": ha, "b.txt": hb}
    assert out["valeur"] == sha256(f"a.txt:{ha}\nb.txt:{hb}".encode()).hexdigest()


def test_fingerprint_ignores_input_order(tmp_path):
    kit = _kit(tmp_path)
    assert kit_fingerprint(kit, ["b.txt", "a.txt"])["valeur"] == kit_fingerprint(kit, ["a.txt", "b.txt"])["valeur"]


def test_fingerprint_changes_with_content(tmp_path):
    kit = _kit(tmp_path)
    before = kit_fingerprint(kit, ["a.txt", "b.txt"])["valeur"]
    (kit / "a.txt").write_bytes(b"changed")
    assert kit_fingerprint(kit, ["a.txt", "b.txt"])["valeur"] != before


@pytest.mark.parametrize("name", ["passport.json", "passport.html"])
def test_fingerprint_refuses_passport_files(tmp_path, name):
    kit = _kit(tmp_path)
    (kit / name).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="se hacher lui-même"):
        kit_fingerprint(kit, ["a.txt", name])
