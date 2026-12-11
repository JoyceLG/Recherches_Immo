"""Stockage des annonces collectées : données brutes, annonce normalisée, historique des prix."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.connectors.base import ProcessedMessage, RawListing
from recherches_immo.domain.enums import EmailStatus, ListingStatus
from recherches_immo.domain.models import (
    Listing,
    PriceHistory,
    ProcessedEmail,
)
from recherches_immo.domain.models import (
    RawListing as RawListingRow,
)

# Champs recopiés de la collecte vers l'annonce (une valeur absente n'efface pas l'existante).
_FIELDS = (
    "url",
    "title",
    "description",
    "property_type",
    "living_area",
    "land_area",
    "rooms",
    "bedrooms",
    "city",
    "postal_code",
    "dpe",
    "ges",
    "published_at",
)


@dataclass
class IngestStats:
    found: int = 0
    new: int = 0
    updated: int = 0
    price_changes: int = 0


def ingest_listings(
    session: Session, source_id: int, items: list[RawListing], now: datetime | None = None
) -> IngestStats:
    now = now or datetime.now(UTC)
    stats = IngestStats(found=len(items))
    # Une même annonce peut figurer dans plusieurs e-mails : on garde la dernière occurrence.
    unique = {item.external_id: item for item in items}
    if not unique:
        return stats

    raws = {
        r.external_id: r
        for r in session.scalars(
            select(RawListingRow).where(
                RawListingRow.source_id == source_id,
                RawListingRow.external_id.in_(unique.keys()),
            )
        )
    }
    listings = {
        row.external_id: row
        for row in session.scalars(
            select(Listing).where(
                Listing.source_id == source_id, Listing.external_id.in_(unique.keys())
            )
        )
    }

    for ext_id, item in unique.items():
        payload, digest = item.to_payload(), item.content_hash()
        raw = raws.get(ext_id)
        if raw is None:
            raw = RawListingRow(
                source_id=source_id,
                external_id=ext_id,
                url=item.url,
                payload=payload,
                content_hash=digest,
                first_seen_at=now,
                last_seen_at=now,
            )
            session.add(raw)
            session.flush()
        else:
            raw.last_seen_at = now
            if raw.content_hash != digest:
                raw.payload, raw.content_hash, raw.url = payload, digest, item.url

        listing = listings.get(ext_id)
        if listing is None:
            listing = Listing(
                source_id=source_id,
                external_id=ext_id,
                raw_listing_id=raw.id,
                price=item.price,
                photos=item.photos,
                attributes=item.extra,
                first_seen_at=now,
                last_seen_at=now,
                status=ListingStatus.ACTIVE,
            )
            _copy_fields(listing, item)
            session.add(listing)
            if item.price is not None:
                listing.price_history.append(PriceHistory(price=item.price, observed_at=now))
            stats.new += 1
            continue

        place_before = (listing.city, listing.postal_code)
        changed = _copy_fields(listing, item)
        if (listing.city, listing.postal_code) != place_before:
            listing.lat = listing.lon = None  # à géocoder de nouveau
        listing.last_seen_at = now
        listing.raw_listing_id = raw.id
        if listing.status != ListingStatus.ACTIVE:
            listing.status = ListingStatus.ACTIVE
            changed = True
        if item.photos and item.photos != listing.photos:
            if not listing.photos or item.photos[0] != listing.photos[0]:
                listing.photo_hash = None
            listing.photos = item.photos
            changed = True
        if item.price is not None and item.price != listing.price:
            listing.price = item.price
            listing.price_changed_at = now
            listing.price_history.append(PriceHistory(price=item.price, observed_at=now))
            stats.price_changes += 1
            changed = True
        if changed:
            listing.needs_processing = True  # bien à recalculer, recherches à rapprocher
            stats.updated += 1
    session.flush()
    return stats


def _copy_fields(listing: Listing, item: RawListing) -> bool:
    changed = False
    for name in _FIELDS:
        value = getattr(item, name)
        if value is not None and value != "" and getattr(listing, name) != value:
            setattr(listing, name, value)
            changed = True
    return changed


def record_messages(session: Session, source_id: int, messages: list[ProcessedMessage]) -> None:
    """Journal des e-mails lus. Un e-mail relu (non reconnu ou en erreur la fois précédente)
    met à jour sa ligne existante."""
    for msg in messages:
        if msg.error:
            status = EmailStatus.ERROR
        elif msg.listings_found == 0:
            status = EmailStatus.UNRECOGNIZED
        else:
            status = EmailStatus.PROCESSED
        message_id = msg.message_id[:512]
        row = session.scalar(select(ProcessedEmail).where(ProcessedEmail.message_id == message_id))
        if row is None:
            row = ProcessedEmail(message_id=message_id)
            session.add(row)
        row.source_id = source_id
        row.sender = msg.sender
        row.subject = msg.subject
        row.received_at = msg.received_at
        row.processed_at = datetime.now(UTC)
        row.status = status
        row.listings_found = msg.listings_found
        row.error = msg.error
    session.flush()


def is_message_processed(session: Session, message_id: str) -> bool:
    """Seuls les e-mails dont des annonces ont été extraites sont définitivement traités. Les
    autres (non reconnus, en erreur) sont relus tant qu'ils restent dans la fenêtre de lecture
    IMAP : une correction de parser s'applique ainsi aux e-mails déjà reçus."""
    status = session.scalar(
        select(ProcessedEmail.status).where(ProcessedEmail.message_id == message_id)
    )
    return status == EmailStatus.PROCESSED
