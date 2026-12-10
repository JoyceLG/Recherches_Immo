from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.api.app import create_app
from recherches_immo.connectors.base import CollectResult, ConnectorError, RawListing
from recherches_immo.domain.enums import Role
from recherches_immo.domain.models import JobRequest, Source
from recherches_immo.services.seed import seed_sources
from tests.helpers import CSRF, login, make_source, make_user

SEARCH: dict[str, Any] = {
    "name": "Maisons autour d'Angers",
    "criteria": {
        "property_types": ["maison"],
        "zone": {"kind": "radius", "label": "Angers", "lat": 47.47, "lon": -0.55, "radius_km": 20},
        "price": {"max": 350000},
        "living_area": {"min": 100},
        "bedrooms_min": 3,
        "land": {"area": {"min": 500}},
        "energy": {"dpe_max": "D"},
        "features_required": ["garage"],
        "keywords": {"exclude": ["Viager", " à rénover "]},
    },
}


@pytest.fixture
def admin(db: Session) -> TestClient:
    client = TestClient(create_app())
    login(client, make_user(db))
    return client


@pytest.fixture
def member(db: Session) -> TestClient:
    client = TestClient(create_app())
    login(client, make_user(db, "membre@foyer.fr", Role.MEMBER))
    return client


def test_connectors_catalog(admin: TestClient) -> None:
    keys = {c["key"]: c for c in admin.get("/api/sources/connectors").json()}
    assert {"email_alert", "html_list"} <= set(keys)
    assert "start_urls" in keys["html_list"]["config_schema"]["properties"]


def test_seed_is_idempotent(db: Session, admin: TestClient) -> None:
    assert seed_sources(db) == 7
    db.commit()
    assert seed_sources(db) == 0
    sources = admin.get("/api/sources").json()
    assert len(sources) == 7 and not any(s["enabled"] for s in sources)


def test_create_and_update_source(admin: TestClient, member: TestClient, db: Session) -> None:
    body = {
        "code": "agence_angers",
        "name": "Agence Angers",
        "kind": "scraper",
        "connector": "html_list",
        "interval_minutes": 360,
        "config": {"start_urls": ["https://agence.example/vente"], "item_selector": "li.bien"},
    }
    assert member.post("/api/sources", json=body, headers=CSRF).status_code == 403
    r = admin.post("/api/sources", json=body, headers=CSRF)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["config"]["max_pages"] == 3  # valeurs par défaut complétées
    assert admin.post("/api/sources", json=body, headers=CSRF).status_code == 409

    bad = admin.patch(
        f"/api/sources/{created['id']}", json={"config": {"start_urls": []}}, headers=CSRF
    )
    assert bad.status_code == 422
    assert bad.json()["detail"][0]["loc"][0] == "config"

    wrong_kind = {**body, "code": "x_y", "kind": "email_alert"}
    assert admin.post("/api/sources", json=wrong_kind, headers=CSRF).status_code == 422
    unknown = {**body, "code": "x_z", "connector": "nope"}
    assert admin.post("/api/sources", json=unknown, headers=CSRF).status_code == 422

    source = db.get(Source, created["id"])
    assert source is not None
    source.auto_disabled, source.consecutive_failures = True, 5
    db.commit()
    r = admin.patch(f"/api/sources/{created['id']}", json={"enabled": True}, headers=CSRF)
    assert r.json()["enabled"] and not r.json()["auto_disabled"]
    assert r.json()["consecutive_failures"] == 0

    assert admin.delete(f"/api/sources/{created['id']}", headers=CSRF).status_code == 204
    assert admin.get("/api/sources").json() == []


def test_run_now_enqueues_request(member: TestClient, db: Session) -> None:
    source = make_source(db)
    r = member.post(f"/api/sources/{source.id}/run", headers=CSRF)
    assert r.status_code == 202
    assert db.scalars(select(JobRequest)).one().source_id == source.id
    assert len(member.get("/api/jobs/pending").json()) == 1
    assert member.post("/api/sources/999/run", headers=CSRF).status_code == 404


def test_source_test_endpoint(
    admin: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_source(db)

    def fake_ok(_db: Session, _source: Source) -> CollectResult:
        return CollectResult(listings=[RawListing(external_id="1", price=1000, description="long")])

    monkeypatch.setattr("recherches_immo.api.routers.sources.trial_collect", fake_ok)
    r = admin.post(f"/api/sources/{source.id}/test", headers=CSRF).json()
    assert r["ok"] and r["items"] == 1 and "description" not in r["sample"][0]

    def fake_fail(_db: Session, _source: Source) -> CollectResult:
        raise ConnectorError("robots.txt interdit")

    monkeypatch.setattr("recherches_immo.api.routers.sources.trial_collect", fake_fail)
    r = admin.post(f"/api/sources/{source.id}/test", headers=CSRF).json()
    assert r == {"ok": False, "items": 0, "sample": [], "message": "robots.txt interdit"}


def test_search_crud(member: TestClient, admin: TestClient) -> None:
    r = member.post("/api/searches", json=SEARCH, headers=CSRF)
    assert r.status_code == 201, r.text
    search = r.json()
    assert search["criteria"]["keywords"]["exclude"] == ["viager", "à rénover"]
    assert search["criteria"]["land"]["buildable"] is None
    assert search["notify"]["channels"] == ["email", "telegram"]

    r = member.patch(
        f"/api/searches/{search['id']}",
        json={
            "active": False,
            "source_ids": None,
            "criteria": {**SEARCH["criteria"], "rooms_min": 5},
        },
        headers=CSRF,
    )
    assert r.status_code == 200
    assert r.json()["active"] is False and r.json()["criteria"]["rooms_min"] == 5

    # Visible par tout le foyer ; l'admin peut la supprimer.
    assert len(admin.get("/api/searches").json()) == 1
    assert admin.delete(f"/api/searches/{search['id']}", headers=CSRF).status_code == 204
    assert member.get(f"/api/searches/{search['id']}").status_code == 404


def test_member_cannot_edit_other_members_search(db: Session, member: TestClient) -> None:
    other = TestClient(create_app())
    login(other, make_user(db, "autre@foyer.fr", Role.MEMBER))
    sid = other.post("/api/searches", json=SEARCH, headers=CSRF).json()["id"]
    assert member.patch(f"/api/searches/{sid}", json={"name": "x"}, headers=CSRF).status_code == 403
    assert member.delete(f"/api/searches/{sid}", headers=CSRF).status_code == 403


@pytest.mark.parametrize(
    "criteria",
    [
        {"zone": {"kind": "communes"}},
        {"zone": {"kind": "departements", "codes": []}},
        {"zone": {"kind": "radius", "label": "X", "lat": 47, "lon": 0, "radius_km": 0}},
        {
            "zone": {"kind": "departements", "codes": ["49"]},
            "price": {"min": 300000, "max": 200000},
        },
        {"zone": {"kind": "departements", "codes": ["49"]}, "property_types": []},
        {"zone": {"kind": "departements", "codes": ["49"]}, "energy": {"dpe_max": "H"}},
        {"zone": {"kind": "departements", "codes": ["49"]}, "champ_inconnu": 1},
        {"zone": {"kind": "communes", "postal_codes": ["4900"]}},
    ],
)
def test_search_validation(member: TestClient, criteria: dict[str, Any]) -> None:
    r = member.post("/api/searches", json={"name": "x", "criteria": criteria}, headers=CSRF)
    assert r.status_code == 422


def test_listings_endpoints(member: TestClient, db: Session) -> None:
    from recherches_immo.connectors.base import RawListing as RL
    from recherches_immo.pipeline.ingest import ingest_listings

    source = make_source(db)
    ingest_listings(
        db,
        source.id,
        [
            RL(external_id="1", title="Maison Angers", price=200000, city="Angers"),
            RL(external_id="2", title="Terrain", price=50000, city="Trélazé"),
        ],
    )
    db.commit()
    page = member.get("/api/listings", params={"q": "angers"}).json()
    assert page["total"] == 1
    detail = member.get(f"/api/listings/{page['items'][0]['id']}").json()
    assert detail["price_history"][0]["price"] == 200000
    assert member.get("/api/listings/9999").status_code == 404
