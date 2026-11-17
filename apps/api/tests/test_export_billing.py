"""Export billing: quote, gate (409 / 402), licences, creator gains, passport without prices (spec 7.8, 7.9)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.billing.ledger import debit
from asaru.core.db import database_for
from asaru.core.media import MediaError

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload
from .test_library_api import publish

pytestmark = needs_ffmpeg


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@pytest.fixture
def client(app):
    """Amel, the filmmaker (buyer)."""
    with TestClient(app) as c:
        register(c)
        yield c


@pytest.fixture
def other(app, client):
    """Bilel, a sound creator; the app's lifespan already runs in `client`."""
    c = TestClient(app)
    register(c, email="bilel@test.tn", pseudonyme="Bilel")
    return c


@pytest.fixture
def wav(settings):
    path = settings.resolve(settings.paths.library_sounds) / "souk_ambiance.wav"
    if not path.exists():
        pytest.skip("ffmpeg absent")
    return path


def credits(c) -> int:
    return c.get("/api/auth/moi").json()["credits"]


def account_id(c) -> str:
    return c.get("/api/auth/moi").json()["account"]["id"]


def rows(settings, sql, *params):
    with database_for(settings).connect() as con:
        con.row_factory = lambda cur, row: dict(zip([d[0] for d in cur.description], row, strict=True))
        return con.execute(sql, params).fetchall()


def foley_project(client, test_video) -> tuple[str, list[dict]]:
    """A foley project (2 credits for 5 s): Amel keeps 48 credits."""
    r = upload(client, test_video, modules=["foley"])
    assert r.status_code == 201, r.text
    pid = r.json()["project"]["id"]
    return pid, [p for p in client.get(f"/api/projects/{pid}/points").json() if p["type"] == "son"]


def place(client, pid, point, sound_id):
    r = client.post(f"/api/projects/{pid}/points/{point['id']}/decision",
                    json={"decision": "reecrit", "proposal": {"chosen": sound_id}})
    assert r.status_code == 200, r.text


def priced_setup(client, other, wav, test_video, prix="20"):
    """Bilel publishes a sound at `prix` (no training consent: 10 % commission); Amel places it once."""
    r = publish(other, wav, prix=prix, consentement_entrainement="false")
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    pid, sons = foley_project(client, test_video)
    place(client, pid, sons[0], sid)
    return pid, sid


def quote(client, pid) -> dict:
    r = client.get(f"/api/projects/{pid}/export/devis")
    assert r.status_code == 200, r.text
    return r.json()


def export(client, pid, total=None):
    if total is None:
        total = quote(client, pid)["total"]
    return client.post(f"/api/projects/{pid}/export", json={"total_accepte": total})


def no_kit(repo, pid) -> bool:
    """No kit published (the project's empty `export/` exists from its creation) and no staging folder left."""
    paths = repo.paths(pid)
    published = paths.export.exists() and any(paths.export.iterdir())
    return not published and not (paths.root / "export.tmp").exists()


def test_quote_lists_fees_and_sound_prices(client, other, wav, test_video):
    pid, sid = priced_setup(client, other, wav, test_video)
    q = quote(client, pid)
    assert q["frais_export"] == 5
    (son,) = q["sons"]
    assert son == {"sound_id": sid, "titre": "Souk El Attarine", "auteur": "Bilel", "createur": 20,
                   "commission": 2, "total": 22, "deja_licencie": False, "est_a_moi": False, "retire": False}
    assert q["total"] == 27
    assert q["solde"] == 48 and q["solde_apres"] == 48 - 27 and q["suffisant"] is True
    assert "owner_id" not in json.dumps(q)


def test_export_charges_and_issues_licences(client, other, settings, wav, test_video):
    pid, sid = priced_setup(client, other, wav, test_video)
    r = export(client, pid)
    assert r.status_code == 200, r.text
    assert credits(client) == 48 - 27

    gains = other.get("/api/compte/gains").json()
    assert gains["en_attente"] == 20 and gains["disponibles"] == 0
    (sale,) = gains["ventes"]
    due = datetime.fromisoformat(sale["disponible_le"])
    assert abs(due - (datetime.now(UTC) + timedelta(days=14))) < timedelta(minutes=1)

    (lic,) = rows(settings, "SELECT * FROM licences WHERE project_id = ?", pid)
    assert (lic["sound_id"], lic["buyer_id"], lic["creator_id"]) == (sid, account_id(client), account_id(other))
    assert (lic["prix_createur"], lic["commission"], lic["total"]) == (20, 2, 22)

    buyer = rows(settings, "SELECT kind, amount, licence_id, sound_id FROM ledger "
                 "WHERE account_id = ? AND project_id = ? ORDER BY id", account_id(client), pid)
    assert [(e["kind"], e["amount"]) for e in buyer] == [("analyse", -2), ("export", -5), ("licence", -22)]
    assert buyer[2]["licence_id"] == lic["id"] and buyer[2]["sound_id"] == sid
    # The sale never names the buyer's project: no project_id, a neutral label.
    (sale_row,) = rows(settings, "SELECT * FROM ledger WHERE kind = 'vente'")
    assert sale_row["project_id"] is None and sale_row["account_id"] == account_id(other)
    assert sale_row["label"] == "Vente du son Souk El Attarine"
    assert "Scène du souk" not in sale_row["label"] and sale_row["licence_id"] == lic["id"]

    passport = client.get(f"/api/projects/{pid}/passport").json()
    assert passport["projet"]["cineaste"] == "Amel"
    (son,) = passport["sons"]
    assert son["licence"]["id"] == lic["id"] and son["licence"]["id"].startswith("LIC-")
    assert son["licence"] == {"id": lic["id"], "type": "par projet, perpétuelle, non exclusive", "gratuite": False}
    text = (client.get(f"/api/projects/{pid}/export/files/passport.json").content.decode("utf-8"))
    assert "prix" not in text and "commission" not in text
    # "total" only as the number of points, never a price.
    assert text.count('"total"') == 1 and passport["points"]["total"] == len(passport["points"]["detail"])
    html = client.get(f"/api/projects/{pid}/export/files/passport.html").text
    assert lic["id"] in html and "Amel" in html and "prix" not in html.lower()
    assert r.json()["stale"] is False


def test_reexport_pays_only_new_sounds(client, other, settings, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    assert export(client, pid).status_code == 200
    first = client.get(f"/api/projects/{pid}/passport").json()["sons"][0]["licence"]["id"]
    balance = credits(client)

    q = quote(client, pid)
    assert q["frais_export"] == 0 and q["total"] == 0 and q["sons"][0]["deja_licencie"] is True
    assert export(client, pid, 0).status_code == 200
    assert credits(client) == balance
    assert client.get(f"/api/projects/{pid}/passport").json()["sons"][0]["licence"]["id"] == first
    assert len(rows(settings, "SELECT id FROM licences WHERE project_id = ?", pid)) == 1
    assert other.get("/api/compte/gains").json()["en_attente"] == 20  # sold once


def test_price_change_between_quote_and_confirm(client, other, repo, wav, test_video):
    pid, sid = priced_setup(client, other, wav, test_video)
    assert quote(client, pid)["total"] == 27
    assert other.put(f"/api/library/{sid}/prix", json={"prix": 40}).status_code == 200
    r = export(client, pid, 27)
    assert r.status_code == 409
    assert r.json()["devis"]["total"] == 49 and r.json()["devis"]["sons"][0]["total"] == 44
    assert isinstance(r.json()["detail"], str)
    assert no_kit(repo, pid) and credits(client) == 48
    assert export(client, pid, 49).status_code == 402  # 48 < 49: the gate still holds


def test_price_change_during_build_charges_nothing(client, other, settings, repo, wav, test_video, monkeypatch):
    """The quote is checked again inside the transaction: a price changed while ffmpeg ran is a 409."""
    import asaru.api.routes as routes
    from asaru.library.publish import set_price

    pid, sid = priced_setup(client, other, wav, test_video)
    real = routes.build_kit
    creator = account_id(other)

    def build_then_reprice(*args, **kwargs):
        info = real(*args, **kwargs)
        set_price(sid, 40, settings, creator)
        return info

    monkeypatch.setattr(routes, "build_kit", build_then_reprice)
    r = export(client, pid, 27)
    assert r.status_code == 409 and r.json()["devis"]["total"] == 49
    assert no_kit(repo, pid) and credits(client) == 48
    assert rows(settings, "SELECT id FROM licences") == []


def test_insufficient_credits_blocks_export(client, other, settings, repo, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    with database_for(settings).connect(immediate=True) as con:
        debit(con, account_id(client), 30, "export", "Test : solde réduit")
    q = quote(client, pid)
    assert q["solde"] == 18 and q["suffisant"] is False and q["solde_apres"] == -9
    r = export(client, pid, 27)
    assert r.status_code == 402 and r.json()["detail"] == "Crédits insuffisants : il manque 9 crédits."
    assert no_kit(repo, pid) and credits(client) == 18
    assert rows(settings, "SELECT id FROM licences") == []


def test_ffmpeg_failure_charges_nothing(client, other, settings, repo, wav, test_video, monkeypatch):
    pid, _ = priced_setup(client, other, wav, test_video)

    def broken_mux(*_args, **_kwargs):
        raise MediaError("ffmpeg en panne (test)")

    monkeypatch.setattr("asaru.export.kit.mux", broken_mux)
    r = export(client, pid, 27)
    assert r.status_code == 422 and "ffmpeg" in r.json()["detail"]
    assert no_kit(repo, pid) and credits(client) == 48
    assert rows(settings, "SELECT id FROM licences") == []
    assert other.get("/api/compte/gains").json()["en_attente"] == 0


def test_leftover_staging_folder_is_replaced(client, other, repo, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    stale = repo.paths(pid).root / "export.tmp"
    stale.mkdir()
    (stale / "reste.txt").write_text("crash précédent", encoding="utf-8")
    assert export(client, pid).status_code == 200
    assert not stale.exists() and not (repo.paths(pid).export / "reste.txt").exists()


def test_own_and_team_sounds_are_free_but_licensed(client, settings, wav, test_video):
    mine = publish(client, wav, prix="20", consentement_entrainement="false").json()["id"]
    pid, sons = foley_project(client, test_video)
    place(client, pid, sons[0], mine)
    place(client, pid, sons[1], "pas_pierre")  # a team sound
    q = quote(client, pid)
    assert q["total"] == 5
    by_id = {s["sound_id"]: s for s in q["sons"]}
    assert by_id[mine]["est_a_moi"] is True and by_id[mine]["total"] == 0
    assert by_id["pas_pierre"]["total"] == 0 and by_id["pas_pierre"]["est_a_moi"] is False

    assert export(client, pid).status_code == 200
    assert credits(client) == 48 - 5
    lic = rows(settings, "SELECT sound_id, creator_id, total, commission FROM licences WHERE project_id = ?", pid)
    assert {(r["sound_id"], r["total"], r["commission"]) for r in lic} == {(mine, 0, 0), ("pas_pierre", 0, 0)}
    assert {r["sound_id"]: r["creator_id"] for r in lic}["pas_pierre"] is None
    assert rows(settings, "SELECT id FROM ledger WHERE kind IN ('vente', 'licence')") == []
    passport = client.get(f"/api/projects/{pid}/passport").json()
    by_sound = {s["id"]: s for s in passport["sons"]}
    assert by_sound[mine]["licence"]["gratuite"] is True
    assert by_sound["pas_pierre"]["licence"]["gratuite"] is True
    assert by_sound["pas_pierre"]["licence_origine"] == "test"
    assert "licence_origine" not in by_sound[mine]


def test_withdrawn_placed_sound_is_still_sold(client, other, settings, wav, test_video):
    pid, sid = priced_setup(client, other, wav, test_video)
    assert other.post(f"/api/library/{sid}/retirer").status_code == 200
    (son,) = quote(client, pid)["sons"]
    assert son["retire"] is True and son["total"] == 22
    r = export(client, pid)
    assert r.status_code == 200, r.text
    assert "1 son(s) mixé(s)" in r.json()["info"]["audio"]
    assert credits(client) == 48 - 27
    assert other.get("/api/compte/gains").json()["en_attente"] == 20


def test_sound_without_file_is_neither_mixed_nor_charged(client, other, settings, wav, test_video):
    pid, sid = priced_setup(client, other, wav, test_video)
    upload_dir = settings.resolve(settings.paths.library_uploads) / sid
    for f in upload_dir.iterdir():
        f.unlink()
    q = quote(client, pid)
    assert q["sons"] == [] and q["total"] == 5
    r = export(client, pid)
    assert r.status_code == 200
    assert any("fichier manquant" in w for w in r.json()["info"]["avertissements"])
    assert rows(settings, "SELECT id FROM licences") == []


def test_export_quote_of_another_account_is_404(client, other, wav, test_video):
    pid, _ = priced_setup(client, other, wav, test_video)
    r = other.get(f"/api/projects/{pid}/export/devis")
    assert r.status_code == 404 and r.json()["detail"].startswith("Projet introuvable")
