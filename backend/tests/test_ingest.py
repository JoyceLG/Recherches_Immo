from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.connectors.base import ProcessedMessage, RawListing
from recherches_immo.domain.enums import EmailStatus, PropertyType
from recherches_immo.domain.models import Listing, PriceHistory, ProcessedEmail
from recherches_immo.pipeline.ingest import ingest_listings, is_message_processed, record_messages
from tests.helpers import make_source

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def _item(ext_id: str = "1", price: int | None = 250000, **kw: object) -> RawListing:
    base: dict[str, object] = {
        "url": f"https://x.fr/{ext_id}",
        "title": "Maison",
        "property_type": PropertyType.MAISON,
        "living_area": 110.0,
        "city": "Angers",
        "postal_code": "49000",
    }
    base.update(kw)
    return RawListing(external_id=ext_id, price=price, **base)  # type: ignore[arg-type]


def test_new_listing_creates_price_history(db: Session) -> None:
    source = make_source(db)
    stats = ingest_listings(db, source.id, [_item("1"), _item("2", price=None)], now=T0)
    db.commit()
    assert (stats.found, stats.new, stats.updated) == (2, 2, 0)
    listing = db.scalar(select(Listing).where(Listing.external_id == "1"))
    assert listing is not None
    assert listing.price == 250000 and listing.city == "Angers"
    assert [p.price for p in listing.price_history] == [250000]
    assert db.scalar(select(Listing).where(Listing.external_id == "2")).price_history == []  # type: ignore[union-attr]


def test_price_drop_is_recorded_once(db: Session) -> None:
    source = make_source(db)
    ingest_listings(db, source.id, [_item(price=250000)], now=T0)
    db.commit()
    stats = ingest_listings(db, source.id, [_item(price=239000)], now=T0 + timedelta(days=3))
    db.commit()
    assert (stats.new, stats.updated, stats.price_changes) == (0, 1, 1)
    # Revue identique : rien ne change
    stats = ingest_listings(db, source.id, [_item(price=239000)], now=T0 + timedelta(days=4))
    db.commit()
    assert (stats.updated, stats.price_changes) == (0, 0)

    listing = db.scalars(select(Listing)).one()
    assert listing.price == 239000
    assert listing.price_changed_at == T0 + timedelta(days=3)
    assert listing.last_seen_at == T0 + timedelta(days=4)
    prices = db.scalars(select(PriceHistory.price).order_by(PriceHistory.observed_at)).all()
    assert prices == [250000, 239000]


def test_missing_values_do_not_erase_existing(db: Session) -> None:
    source = make_source(db)
    ingest_listings(db, source.id, [_item(land_area=800.0, dpe="D")], now=T0)
    db.commit()
    ingest_listings(db, source.id, [_item(land_area=None, dpe=None, city=None)], now=T0)
    db.commit()
    listing = db.scalars(select(Listing)).one()
    assert (float(listing.land_area or 0), listing.dpe, listing.city) == (800.0, "D", "Angers")


def test_duplicates_in_one_batch(db: Session) -> None:
    source = make_source(db)
    stats = ingest_listings(db, source.id, [_item(price=1000), _item(price=2000)], now=T0)
    db.commit()
    assert stats.new == 1
    assert db.scalars(select(Listing.price)).one() == 2000


def test_processed_messages(db: Session) -> None:
    source = make_source(db)
    record_messages(
        db,
        source.id,
        [
            ProcessedMessage("<a@x>", "n@lbc.fr", "Alerte", T0, listings_found=2),
            ProcessedMessage("<b@x>", "n@lbc.fr", "Newsletter", T0, listings_found=0),
            ProcessedMessage("<c@x>", "n@lbc.fr", "Cassé", T0, listings_found=0, error="boom"),
        ],
    )
    db.commit()
    statuses = dict(db.execute(select(ProcessedEmail.message_id, ProcessedEmail.status)).all())  # type: ignore[arg-type]
    assert statuses == {
        "<a@x>": EmailStatus.PROCESSED,
        "<b@x>": EmailStatus.UNRECOGNIZED,
        "<c@x>": EmailStatus.ERROR,
    }
    assert is_message_processed(db, "<a@x>")
    assert not is_message_processed(db, "<z@x>")
    # Non reconnu ou en erreur : relu à la collecte suivante (correction de parser, panne réseau).
    assert not is_message_processed(db, "<b@x>")
    assert not is_message_processed(db, "<c@x>")

    # Une relecture met à jour la ligne existante.
    record_messages(
        db, source.id, [ProcessedMessage("<b@x>", "n@lbc.fr", "Newsletter", T0, listings_found=3)]
    )
    db.commit()
    rows = db.scalars(select(ProcessedEmail).where(ProcessedEmail.message_id == "<b@x>")).all()
    assert len(rows) == 1
    assert (rows[0].status, rows[0].listings_found) == (EmailStatus.PROCESSED, 3)
    assert is_message_processed(db, "<b@x>")
