import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from recherches_immo.api.app import create_app
from recherches_immo.services import geo
from tests.helpers import login, make_user

SAMPLE = [
    {
        "nom": "Angers",
        "code": "49007",
        "codesPostaux": ["49000", "49100"],
        "codeDepartement": "49",
        "centre": {"type": "Point", "coordinates": [-0.5517, 47.4819]},
    }
]


def test_search_communes_by_name_and_postal_code() -> None:
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=SAMPLE)

    transport = httpx.MockTransport(handler)
    result = geo.search_communes("Angers", transport=transport)
    assert result[0].insee == "49007" and result[0].lat == 47.4819
    assert seen[0].params["nom"] == "Angers"
    geo.search_communes("49000", transport=transport)
    assert seen[1].params["codePostal"] == "49000"
    assert geo.search_communes("  ") == []


def test_geo_endpoint(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(create_app())
    login(client, make_user(db))
    monkeypatch.setattr(
        geo,
        "search_communes",
        lambda q: [geo.Commune("49007", "Angers", ["49000"], "49", 47.48, -0.55)],
    )
    r = client.get("/api/geo/communes", params={"q": "ang"})
    assert r.status_code == 200 and r.json()[0]["name"] == "Angers"

    def boom(q: str) -> list[geo.Commune]:
        raise httpx.ConnectError("down")

    monkeypatch.setattr(geo, "search_communes", boom)
    assert client.get("/api/geo/communes", params={"q": "ang"}).status_code == 502
