"""Pipeline des biens sur une vraie base : géocodage (cache), dédoublonnage, prix, matching."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from recherches_immo.connectors.base import RawListing
from recherches_immo.domain.enums import PropertyType
from recherches_immo.domain.models import (
    GeoPlace,
    Listing,
    Property,
    PropertyPrice,
    Search,
    SearchMatch,
)
from recherches_immo.pipeline.ingest import ingest_listings
from recherches_immo.services.geocoding import GeocodingUnavailable, Place
from recherches_immo.services.properties import process_pending
from tests.helpers import make_source

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

PLACES = {
    "49500": Place("49331", "Segré-en-Anjou Bleu", "49500", 47.686, -0.872),
    "49130": Place("49278", "Sainte-Gemmes-sur-Loire", "49130", 47.43, -0.57),
}


class FakeGeocoder:
    def __init__(self, down: bool = False) -> None:
        self.calls: list[tuple[str | None, str | None]] = []
        self.down = down

    def locate(self, city: str | None, postal_code: str | None) -> Place | None:
        self.calls.append((city, postal_code))
        if self.down:
            raise GeocodingUnavailable("panne simulée")
        return PLACES.get(postal_code or "")


def no_photo(url: str) -> str | None:
    return None


def item(ext_id: str, **kw: Any) -> RawListing:
    base: dict[str, Any] = {
        "external_id": ext_id,
        "url": f"https://site.example/{ext_id}",
        "title": "Maison 4 chambres de plain-pied à Segré",
        "property_type": PropertyType.MAISON,
        "price": 233200,
        "living_area": 108.0,
        "land_area": 746.0,
        "bedrooms": 4,
        "city": "SEGRE EN ANJOU BLEU",
        "postal_code": "49500",
        "photos": [f"https://photos.example/{ext_id}.jpg"],
    }
    base.update(kw)
    return RawListing(**base)


def search(db: Session, **criteria: Any) -> Search:
    data: dict[str, Any] = {
        "zone": {"kind": "departements", "codes": ["49"]},
        "property_types": ["maison", "terrain"],
    }
    data.update(criteria)
    s = Search(name="Test", criteria=data, notify={})
    db.add(s)
    db.commit()
    return s


def run(db: Session, geocoder: FakeGeocoder | None = None, now: datetime = T0) -> Any:
    stats = process_pending(db, geocoder or FakeGeocoder(), no_photo, now=now)
    db.commit()
    return stats


def test_same_house_on_two_sources_forms_one_property(db: Session) -> None:
    agence, portail = make_source(db, "agence"), make_source(db, "portail")
    ingest_listings(db, agence.id, [item("a1")], now=T0)
    ingest_listings(
        db, portail.id, [item("p1", price=229000, title="Plain-pied 4 ch. Segré", rooms=5)], now=T0
    )
    geocoder = FakeGeocoder()
    stats = run(db, geocoder)

    assert (stats.listings, stats.new_properties, stats.merged) == (2, 1, 1)
    prop = db.scalars(select(Property)).one()
    assert prop.price == 229000  # le moins cher des deux
    assert prop.previous_price is None  # pas une baisse : une autre annonce moins chère
    assert (prop.insee_code, prop.lat, prop.lon) == ("49331", 47.686, -0.872)
    assert prop.city == "Segré-en-Anjou Bleu"
    assert len(prop.photos) == 2 and prop.rooms == 5
    assert prop.attributes["features"] == {"plain_pied": True}
    assert db.scalar(select(func.count()).select_from(Listing).where(Listing.needs_processing)) == 0
    # Cache du géocodage : un seul appel pour deux annonces de la même commune.
    assert geocoder.calls == [("SEGRE EN ANJOU BLEU", "49500")]
    assert db.get(GeoPlace, "segre en anjou bleu|49500") is not None


def test_different_houses_stay_apart(db: Session) -> None:
    source = make_source(db)
    ingest_listings(
        db,
        source.id,
        [item("x1"), item("x2", price=189000, living_area=74.0, bedrooms=2, land_area=400.0)],
        now=T0,
    )
    assert run(db).new_properties == 2


def test_price_drop_on_existing_listing(db: Session) -> None:
    source = make_source(db)
    ingest_listings(db, source.id, [item("a1")], now=T0)
    run(db)
    later = T0 + timedelta(days=3)
    ingest_listings(db, source.id, [item("a1", price=219000)], now=later)
    run(db, now=later)
    prop = db.scalars(select(Property)).one()
    assert (prop.price, prop.previous_price, prop.price_changed_at) == (219000, 233200, later)
    prices = db.scalars(select(PropertyPrice.price).order_by(PropertyPrice.observed_at)).all()
    assert prices == [233200, 219000]


def test_geocoding_outage_defers_processing(db: Session) -> None:
    source = make_source(db)
    ingest_listings(db, source.id, [item("a1")], now=T0)
    stats = run(db, FakeGeocoder(down=True))
    assert stats.deferred and stats.listings == 0
    assert db.scalar(select(func.count()).select_from(Property)) == 0
    assert run(db).listings == 1  # repris au passage suivant


def test_matching_and_rematch(db: Session) -> None:
    source = make_source(db)
    s = search(db, price={"max": 240000}, energy={"dpe_max": "D"})
    ingest_listings(
        db,
        source.id,
        [
            item("m1"),
            item("m2", price=320250, postal_code="49130", city="Sainte-Gemmes-sur-Loire"),
            item("t1", property_type=PropertyType.TERRAIN, title="Terrain à bâtir", price=96900,
                 living_area=None, bedrooms=None, land_area=716.0, postal_code="49130"),
        ],
        now=T0,
    )  # fmt: skip
    stats = run(db)
    matches = {m.property_id: m for m in db.scalars(select(SearchMatch))}
    props = {p.price: p for p in db.scalars(select(Property))}
    house, terrain = props[233200], props[96900]
    assert set(matches) == {house.id, terrain.id}  # la maison à 320 250 € dépasse le budget
    assert matches[house.id].to_check == ["DPE inconnu"]
    assert matches[terrain.id].to_check == []  # pas de DPE pour un terrain
    assert stats.matches_added == 2
    assert db.get_one(Search, s.id).needs_rematch is False

    # Budget modifié : la recherche est recalculée entièrement.
    s.criteria = {**s.criteria, "price": {"max": 100000}}
    s.needs_rematch = True
    db.commit()
    stats = run(db)
    assert {m.property_id for m in db.scalars(select(SearchMatch))} == {terrain.id}
    assert stats.matches_removed == 1


def test_search_restricted_to_sources(db: Session) -> None:
    a, b = make_source(db, "a"), make_source(db, "b")
    s = search(db)
    s.source_ids = [b.id]
    db.commit()
    ingest_listings(db, a.id, [item("a1")], now=T0)
    run(db)
    assert db.scalar(select(func.count()).select_from(SearchMatch)) == 0
