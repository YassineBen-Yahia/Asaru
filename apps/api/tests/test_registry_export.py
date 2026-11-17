"""The export creates or refreshes the project's registry entry; the embargo is set at the first export only."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.billing.ledger import debit
from asaru.core.config import RegistreCfg
from asaru.core.db import database_for
from asaru.registry import store

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload
from .test_export_billing import (
    account_id,
    credits,
    exported_then_new_sound,
    no_kit,
    priced_setup,
    quote,
    rows,
)

pytestmark = needs_ffmpeg


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@pytest.fixture
def client(app):
    """Amel, the filmmaker, with purchased credits (the free sign-up ones never pay a paying sound)."""
    with TestClient(app) as c:
        register(c)
        with database_for(app.state.settings).connect() as con:
            con.execute("UPDATE ledger SET kind = 'achat_pack' WHERE kind = 'pack_offert'")
        yield c


@pytest.fixture
def other(app, client):
    c = TestClient(app)
    register(c, email="bilel@test.tn", pseudonyme="Bilel")
    return c


@pytest.fixture
def wav(settings):
    path = settings.resolve(settings.paths.library_sounds) / "souk_ambiance.wav"
    if not path.exists():
        pytest.skip("ffmpeg absent")
    return path


def export_with(client, pid, total=None, **extra):
    if total is None:
        total = quote(client, pid)["total"]
    return client.post(f"/api/projects/{pid}/export", json={"total_accepte": total, **extra})


def entry_rows(settings):
    return rows(settings, "SELECT * FROM registre")


def test_first_export_creates_entry_published_today(client, other, settings, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    r = export_with(client, pid)
    assert r.status_code == 200, r.text
    (row,) = entry_rows(settings)
    assert row["publie_le"] == store.today_utc().isoformat() and row["statut"] == "valide"
    passport = client.get(f"/api/projects/{pid}/passport").json()
    link = f"http://localhost:3000/registre/{row['public_id']}"
    assert passport["public"] == {"id": row["public_id"], "lien": link, "publie_le": row["publie_le"]}
    assert r.json()["registre"] == {"id": row["public_id"], "lien": link, "publie_le": row["publie_le"],
                                    "publie": True}
    data = json.loads(row["data"])
    assert data["titre"] == "Scène du souk" and data["cineaste"] == "Amel"
    assert data["sons"][0]["auteur"] == "Bilel" and data["sons"][0]["licence_id"].startswith("LIC-")
    assert data["empreinte"] == passport["empreinte"]["valeur"]


def test_embargo_sets_future_date_and_hides_entry(client, other, settings, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    tomorrow = (store.today_utc() + timedelta(days=1)).isoformat()
    r = export_with(client, pid, publication_differee=tomorrow)
    assert r.status_code == 200, r.text
    (row,) = entry_rows(settings)
    assert row["publie_le"] == tomorrow
    assert r.json()["registre"]["publie"] is False and r.json()["registre"]["publie_le"] == tomorrow
    kit = client.get(f"/api/projects/{pid}/export").json()
    assert kit["registre"]["publie"] is False


@pytest.mark.parametrize("past_or_beyond", ["past", "beyond"])
def test_embargo_rejected_cases(client, other, settings, repo, wav, test_video, past_or_beyond):
    pid, _ = priced_setup(client, other, wav, test_video)
    today = store.today_utc()
    bad = today - timedelta(days=1) if past_or_beyond == "past" else store.max_publication_date(
        today, RegistreCfg()) + timedelta(days=1)
    r = export_with(client, pid, publication_differee=bad.isoformat())
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    assert entry_rows(settings) == [] and credits(client) == 48 and no_kit(repo, pid)


def test_reexport_with_date_is_422_and_keeps_entry(client, other, settings, repo, wav, test_video):
    pid, _, _ = exported_then_new_sound(client, other, repo, wav, test_video)
    (before,) = entry_rows(settings)
    assert len(json.loads(before["data"])["sons"]) == 1
    soon = (store.today_utc() + timedelta(days=2)).isoformat()
    refused = export_with(client, pid, publication_differee=soon)
    assert refused.status_code == 422 and "fixée au premier export" in refused.json()["detail"]
    assert credits(client) == 48 - 27  # nothing debited by the refused export
    r = export_with(client, pid)
    assert r.status_code == 200, r.text
    (after,) = entry_rows(settings)
    assert (after["public_id"], after["publie_le"], after["premier_export_le"]) == (
        before["public_id"], before["publie_le"], before["premier_export_le"])
    assert len(json.loads(after["data"])["sons"]) == 2  # the snapshot follows the new kit
    passport = client.get(f"/api/projects/{pid}/passport").json()
    assert passport["public"]["id"] == before["public_id"]


def test_failed_exports_create_no_entry(client, other, settings, repo, wav, test_video, monkeypatch):
    from asaru.core.media import MediaError

    pid, _ = priced_setup(client, other, wav, test_video)

    def broken_mux(*_a, **_k):
        raise MediaError("ffmpeg en panne (test)")

    monkeypatch.setattr("asaru.export.kit.mux", broken_mux)
    assert export_with(client, pid, total=27).status_code == 422  # the kit could not be built
    monkeypatch.undo()
    assert export_with(client, pid, total=1).status_code == 409  # stale quote
    with database_for(settings).connect(immediate=True) as con:
        debit(con, account_id(client), 30, "export", "Test : solde réduit")
    assert export_with(client, pid, total=27).status_code == 402  # not enough credits
    assert entry_rows(settings) == [] and no_kit(repo, pid)


def test_quote_exposes_embargo_fields(client, other, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    q = quote(client, pid)
    assert q["embargo_possible"] is True
    assert q["embargo_max"] == store.max_publication_date(store.today_utc(), RegistreCfg()).isoformat()
    assert export_with(client, pid).status_code == 200
    assert quote(client, pid)["embargo_possible"] is False


def test_export_without_sounds_then_reexport_updates_hash(client, settings, test_video):
    r = upload(client, test_video, modules=["subtitles"])
    assert r.status_code == 201, r.text
    pid = r.json()["project"]["id"]
    assert export_with(client, pid).status_code == 200
    (first,) = entry_rows(settings)
    assert json.loads(first["data"])["sons"] == []
    assert export_with(client, pid).status_code == 200
    (second,) = entry_rows(settings)
    kit_hash = client.get(f"/api/projects/{pid}/passport").json()["empreinte"]["valeur"]
    assert json.loads(second["data"])["empreinte"] == kit_hash
    assert second["public_id"] == first["public_id"]


def test_entry_survives_project_deletion(client, settings, test_video):
    r = upload(client, test_video, modules=["subtitles"])
    pid = r.json()["project"]["id"]
    assert export_with(client, pid).status_code == 200
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    (row,) = entry_rows(settings)
    assert row["project_id"] == pid
