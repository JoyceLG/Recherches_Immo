from pathlib import Path

import httpx
import pytest

from recherches_immo.connectors.base import CollectContext, ConnectorError
from recherches_immo.connectors.scrapers.html_list import HtmlListConnector
from recherches_immo.connectors.scrapers.http import PoliteHttpClient
from recherches_immo.core.config import get_settings
from recherches_immo.domain.enums import PropertyType

CONFIG = {
    "start_urls": ["https://agence.example/vente/resultats"],
    "item_selector": "li.bien",
    "link_selector": "a.lien",
    "fields": {
        "title": ".titre",
        "price": ".prix",
        "surface": ".surface",
        "location": ".lieu",
        "image": "img.photo@src",
    },
    "external_id_regex": r"ref-(\d+)",
    "next_page_selector": "a.next",
    "max_pages": 3,
    "min_delay_s": 2,
}


def _client(
    fixtures_dir: Path, robots: str = "", sleeps: list[float] | None = None
) -> PoliteHttpClient:
    pages = {
        "/vente/resultats": (fixtures_dir / "html" / "agence_resultats_p1.html").read_text(),
        "/vente/resultats?page=2": (fixtures_dir / "html" / "agence_resultats_p2.html").read_text(),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode()
        if path == "/robots.txt":
            return httpx.Response(200, text=robots) if robots else httpx.Response(404)
        if path in pages:
            return httpx.Response(200, text=pages[path])
        return httpx.Response(404)

    return PoliteHttpClient(
        user_agent="test-agent",
        min_delay_s=2,
        transport=httpx.MockTransport(handler),
        sleep=(sleeps.append if sleeps is not None else lambda _s: None),
    )


def _ctx(dry_run: bool = False) -> CollectContext:
    return CollectContext(settings=get_settings(), source_code="agence", dry_run=dry_run)


def test_scraper_parses_pages_and_follows_pagination(fixtures_dir: Path) -> None:
    sleeps: list[float] = []
    connector = HtmlListConnector(CONFIG)
    connector.client = _client(fixtures_dir, sleeps=sleeps)
    result = connector.collect(_ctx())
    by_id = {x.external_id: x for x in result.listings}
    assert set(by_id) == {"10452", "10460", "10470"}

    maison = by_id["10452"]
    assert maison.url == "https://agence.example/vente/maison-angers-49000/ref-10452"
    assert maison.title == "Maison familiale 6 pièces"
    assert maison.property_type == PropertyType.MAISON
    assert (maison.price, maison.living_area, maison.land_area) == (325000, 135, 900)
    assert (maison.rooms, maison.bedrooms, maison.dpe) == (6, 4, "C")
    assert (maison.city, maison.postal_code) == ("Angers", "49000")
    assert maison.photos == ["https://agence.example/photos/10452.jpg"]

    terrain = by_id["10460"]
    assert terrain.property_type == PropertyType.TERRAIN
    assert terrain.land_area == 620

    # Délai de politesse respecté entre les deux pages du même site.
    assert sleeps and all(s <= 2 for s in sleeps)


def test_scraper_dry_run_reads_one_page(fixtures_dir: Path) -> None:
    connector = HtmlListConnector(CONFIG)
    connector.client = _client(fixtures_dir)
    assert len(connector.collect(_ctx(dry_run=True)).listings) == 2


def test_scraper_respects_robots_txt(fixtures_dir: Path) -> None:
    connector = HtmlListConnector(CONFIG)
    connector.client = _client(fixtures_dir, robots="User-agent: *\nDisallow: /vente/\n")
    with pytest.raises(ConnectorError, match=r"robots\.txt"):
        connector.collect(_ctx())


def test_scraper_wrong_selectors_raise(fixtures_dir: Path) -> None:
    connector = HtmlListConnector({**CONFIG, "item_selector": "div.inexistant"})
    connector.client = _client(fixtures_dir)
    with pytest.raises(ConnectorError, match="sélecteurs"):
        connector.collect(_ctx())


def test_scraper_config_validation() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        HtmlListConnector.validate_config({**CONFIG, "fields": {"inconnu": ".x"}})
    with pytest.raises(ValidationError):
        HtmlListConnector.validate_config({**CONFIG, "start_urls": []})
