"""API du lot 2a : résultats, fiche, statut commun, notes, appareils de confiance."""

from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.api.app import create_app
from recherches_immo.domain.enums import PropertyType, Role
from recherches_immo.domain.models import Search, TrustedDevice, User
from recherches_immo.pipeline.ingest import ingest_listings
from recherches_immo.services.properties import process_pending
from tests.helpers import CSRF, PASSWORD, login, make_source, make_user
from tests.test_biens import T0, FakeGeocoder, item, no_photo


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def biens(db: Session) -> Search:
    """Deux maisons (dont une vue sur deux sites) et un terrain, une recherche « maisons »."""
    agence, portail = make_source(db, "agence"), make_source(db, "portail")
    search = Search(
        name="Maisons du 49",
        criteria={"zone": {"kind": "departements", "codes": ["49"]}, "property_types": ["maison"]},
        notify={},
    )
    db.add(search)
    db.commit()
    ingest_listings(
        db,
        agence.id,
        [
            item("a1"),
            item("a2", price=320250, postal_code="49130", city="Sainte-Gemmes-sur-Loire",
                 title="Maison récente", living_area=88.0, bedrooms=3),
            item("t1", property_type=PropertyType.TERRAIN, title="Terrain à bâtir",
                 price=96900, living_area=None, bedrooms=None, land_area=716.0),
        ],
        now=T0,
    )  # fmt: skip
    ingest_listings(db, portail.id, [item("p1", price=229000)], now=T0 + timedelta(hours=1))
    process_pending(db, FakeGeocoder(), no_photo, now=T0)
    db.commit()
    return search


def test_results_list_and_counts(client: TestClient, db: Session, biens: Search) -> None:
    login(client, make_user(db))
    page = client.get("/api/properties").json()
    assert page["total"] == 3 and page["counts"] == {"nouveau": 3}

    page = client.get("/api/properties", params={"search_id": biens.id, "sort": "price_asc"})
    data = page.json()
    assert [p["price"] for p in data["items"]] == [229000, 320250]
    first = data["items"][0]
    assert first["sources_count"] == 2 and first["to_check"] == []
    assert first["photo"].startswith("https://photos.example/")
    assert client.get("/api/properties", params={"q": "terrain"}).json()["total"] == 1
    assert client.get("/api/properties", params={"status": "favori"}).json()["total"] == 0
    assert client.get("/api/properties", params={"status": "inconnu"}).status_code == 422

    points = client.get("/api/properties/map", params={"search_id": biens.id}).json()
    assert {(p["lat"], p["lon"]) for p in points} == {(47.686, -0.872), (47.43, -0.57)}


def test_detail_status_and_notes(client: TestClient, db: Session, biens: Search) -> None:
    admin = make_user(db)
    member = make_user(db, "membre@foyer.fr", role=Role.MEMBER)
    login(client, member)
    pid = client.get("/api/properties", params={"sort": "price_asc"}).json()["items"][1]["id"]

    detail = client.get(f"/api/properties/{pid}").json()
    assert [m["source_name"] for m in detail["listings"]] == ["Agence test", "Agence test"]
    assert [p["price"] for p in detail["price_history"]] == [233200, 229000]
    assert detail["matches"] == [
        {
            "search_id": biens.id,
            "search_name": "Maisons du 49",
            "to_check": [],
            "first_matched_at": detail["matches"][0]["first_matched_at"],
        }
    ]

    r = client.patch(f"/api/properties/{pid}/status", json={"status": "favori"}, headers=CSRF)
    assert r.status_code == 200
    assert r.json()["status"] == "favori" and r.json()["status_changed_by"] == "membre"
    assert [h["status"] for h in r.json()["status_history"]] == ["favori"]
    counts = client.get("/api/properties").json()["counts"]
    assert counts == {"nouveau": 2, "favori": 1}

    r = client.post(f"/api/properties/{pid}/notes", json={"body": " Visite samedi "}, headers=CSRF)
    assert r.status_code == 201 and r.json()["body"] == "Visite samedi"
    note_id = r.json()["id"]
    assert client.get("/api/properties").json()["items"][0]["notes_count"] in (0, 1)

    # L'administrateur peut modifier la note d'un membre ; un autre membre non.
    other = TestClient(create_app())
    login(other, admin)
    r = other.patch(f"/api/properties/{pid}/notes/{note_id}", json={"body": "ok"}, headers=CSRF)
    assert r.status_code == 200
    third = make_user(db, "autre@foyer.fr", role=Role.MEMBER)
    other = TestClient(create_app())
    login(other, third)
    assert other.delete(f"/api/properties/{pid}/notes/{note_id}", headers=CSRF).status_code == 403
    assert client.delete(f"/api/properties/{pid}/notes/{note_id}", headers=CSRF).status_code == 204
    assert client.get("/api/properties/999999").status_code == 404


# --- Appareils de confiance -----------------------------------------------------------------


def _password(client: TestClient, user: User) -> dict[str, object]:
    r = client.post(
        "/api/auth/login", json={"email": user.email, "password": PASSWORD}, headers=CSRF
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _totp(client: TestClient, user: User, trust: bool) -> None:
    assert user.totp_secret
    code = pyotp.TOTP(user.totp_secret).now()
    r = client.post(
        "/api/auth/totp/verify", json={"code": code, "trust_device": trust}, headers=CSRF
    )
    assert r.status_code == 200 and r.json()["stage"] == "full"


def test_trusted_device_skips_totp(client: TestClient, db: Session) -> None:
    user = make_user(db)
    state = _password(client, user)
    assert state["stage"] == "totp_pending" and state["trusted_device_days"] == 30
    _totp(client, user, trust=True)
    assert client.cookies.get("ri_device")
    client.post("/api/auth/logout", headers=CSRF)

    # Appareil de confiance : le mot de passe suffit.
    assert _password(client, user)["stage"] == "full"
    devices = client.get("/api/auth/devices").json()
    assert len(devices) == 1 and devices[0]["current"] is True
    assert devices[0]["label"] == "Navigateur sur système inconnu"

    # Un autre navigateur (sans le cookie) doit toujours saisir le code.
    assert _password(TestClient(create_app()), user)["stage"] == "totp_pending"

    # Revalidation au bout de la durée de confiance.
    device = db.scalars(select(TrustedDevice)).one()
    device.totp_verified_at = datetime.now(UTC) - timedelta(days=31)
    db.commit()
    assert _password(client, user)["stage"] == "totp_pending"
    _totp(client, user, trust=True)  # prolonge le même appareil
    db.expire_all()
    assert len(db.scalars(select(TrustedDevice)).all()) == 1
    assert _password(client, user)["stage"] == "full"

    # Révocation depuis « Mon compte ».
    device_id = client.get("/api/auth/devices").json()[0]["id"]
    assert client.delete(f"/api/auth/devices/{device_id}", headers=CSRF).status_code == 204
    assert _password(client, user)["stage"] == "totp_pending"


def test_password_change_revokes_devices(client: TestClient, db: Session) -> None:
    user = make_user(db)
    _password(client, user)
    _totp(client, user, trust=True)
    r = client.post(
        "/api/auth/password",
        json={"current_password": PASSWORD, "new_password": "nouveau-mot-de-passe-42"},
        headers=CSRF,
    )
    assert r.status_code == 200
    r = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": "nouveau-mot-de-passe-42"},
        headers=CSRF,
    )
    assert r.json()["stage"] == "totp_pending"


def test_security_settings(client: TestClient, db: Session) -> None:
    admin = make_user(db)
    login(client, admin)
    assert client.get("/api/settings/security").json() == {"trusted_device_days": 30}
    r = client.put("/api/settings/security", json={"trusted_device_days": 0}, headers=CSRF)
    assert r.status_code == 200
    # Fonction désactivée : la case n'est plus proposée et le code est toujours demandé.
    other = TestClient(create_app())
    state = _password(other, admin)
    assert state["trusted_device_days"] == 0
    _totp(other, admin, trust=True)
    assert not other.cookies.get("ri_device")

    member = make_user(db, "membre@foyer.fr", role=Role.MEMBER)
    member_client = TestClient(create_app())
    login(member_client, member)
    assert member_client.get("/api/settings/security").status_code == 403
    r = client.put("/api/settings/security", json={"trusted_device_days": 400}, headers=CSRF)
    assert r.status_code == 422
