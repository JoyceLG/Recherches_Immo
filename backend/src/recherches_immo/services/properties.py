"""Des annonces aux biens : géocodage, dédoublonnage, agrégation, rapprochement des recherches.

Le worker appelle `process_pending` après les collectes. Chaque annonce nouvelle ou modifiée
(`listings.needs_processing`) est :

1. géocodée à la commune (cache `geo_places`) ;
2. rattachée à un bien existant (annonce du même bien sur un autre site, voir
   `pipeline.dedup`) ou à un nouveau bien ;
3. puis le bien est recalculé (prix le plus bas, photos, caractéristiques, historique des prix)
   et rapproché des recherches actives (`search_matches`).

Si le géocodage est indisponible, le traitement s'arrête et reprendra au passage suivant.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from geoalchemy2 import WKTElement
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from recherches_immo.core.config import Settings, get_settings
from recherches_immo.core.logging import get_logger
from recherches_immo.domain.enums import ListingStatus, PropertyType
from recherches_immo.domain.models import (
    Listing,
    Property,
    PropertyPrice,
    Search,
    SearchMatch,
)
from recherches_immo.pipeline import dedup, features
from recherches_immo.pipeline.matching import PropertyFacts, evaluate
from recherches_immo.schemas.criteria import SearchCriteria
from recherches_immo.services.geocoding import (
    CommuneGeocoder,
    Geocoder,
    GeocodingUnavailable,
    cached_locate,
    normalize_name,
)
from recherches_immo.services.photos import HttpPhotoHasher, PhotoHasher

log = get_logger(__name__)

MAX_PHOTOS = 30
_COUNTERS = ("listings", "new_properties", "merged", "matches_added", "matches_removed")


@dataclass
class ProcessStats:
    listings: int = 0
    new_properties: int = 0
    merged: int = 0
    matches_added: int = 0
    matches_removed: int = 0
    deferred: bool = False


def _point(lat: float, lon: float) -> WKTElement:
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


# --- 1. Géocodage ---------------------------------------------------------------------------


def geocode_listing(session: Session, listing: Listing, geocoder: Geocoder | None) -> None:
    if geocoder is None or listing.lat is not None:
        return
    place = cached_locate(session, geocoder, listing.city, listing.postal_code)
    if place is None:
        return
    listing.insee_code = place.insee_code
    listing.lat, listing.lon = place.lat, place.lon
    listing.location = _point(place.lat, place.lon)
    if not listing.postal_code and place.postal_code:
        listing.postal_code = place.postal_code
    if not listing.city or normalize_name(listing.city) == normalize_name(place.name):
        # « MURS ERIGNE » → « Mûrs-Erigné ». Une ancienne commune garde son nom d'origine.
        listing.city = place.name


# --- 2. Dédoublonnage -----------------------------------------------------------------------


def _candidate(listing: Listing) -> dedup.Candidate:
    return dedup.Candidate(
        price=listing.price,
        living_area=float(listing.living_area) if listing.living_area is not None else None,
        land_area=float(listing.land_area) if listing.land_area is not None else None,
        rooms=listing.rooms,
        bedrooms=listing.bedrooms,
        photo_hash=listing.photo_hash,
        text=" ".join(filter(None, (listing.title, listing.description))),
    )


def find_property(session: Session, listing: Listing) -> int | None:
    """Bien existant auquel rattacher l'annonce, ou None."""
    stmt = select(Listing).where(
        Listing.property_id.is_not(None),
        Listing.id != listing.id,
        Listing.property_type == listing.property_type,
    )
    if listing.insee_code:
        stmt = stmt.where(Listing.insee_code == listing.insee_code)
    elif listing.postal_code:
        stmt = stmt.where(Listing.postal_code == listing.postal_code)
    else:
        return None
    me = _candidate(listing)
    best: tuple[int, int] | None = None  # (score, property_id)
    for other in session.scalars(stmt):
        same_source = other.source_id == listing.source_id
        if not dedup.same_property(me, _candidate(other), same_source=same_source):
            continue
        points = dedup.score(me, _candidate(other)) + (10 if same_source else 0)
        assert other.property_id is not None
        if best is None or points > best[0]:
            best = (points, other.property_id)
    return best[1] if best else None


def attach_property(
    session: Session, listing: Listing, stats: ProcessStats
) -> tuple[Property, bool]:
    """Bien de l'annonce, et True si l'annonce vient d'y être rattachée."""
    if listing.property_id is not None:
        prop = session.get(Property, listing.property_id)
        if prop is not None:
            return prop, False
    property_id = find_property(session, listing)
    if property_id is not None:
        stats.merged += 1
        listing.property_id = property_id
        return session.get_one(Property, property_id), True
    prop = Property(
        property_type=listing.property_type,
        first_seen_at=listing.first_seen_at,
        last_seen_at=listing.last_seen_at,
        photos=[],
        attributes={},
    )
    session.add(prop)
    session.flush()
    listing.property_id = prop.id
    stats.new_properties += 1
    return prop, True


# --- 3. Agrégation --------------------------------------------------------------------------


def _first(members: list[Listing], attr: str) -> Any:
    for m in members:
        value = getattr(m, attr)
        if value not in (None, ""):
            return value
    return None


def refresh_property(
    session: Session, prop: Property, now: datetime, price_event: bool = True
) -> None:
    """Recalcule le bien à partir de ses annonces. `price_event` : un changement de prix est
    une vraie évolution (annonce existante modifiée), et non l'arrivée d'une nouvelle annonce
    du même bien à un autre prix."""
    members = list(session.scalars(select(Listing).where(Listing.property_id == prop.id)))
    if not members:
        prop.is_active = False
        return
    active = [m for m in members if m.status == ListingStatus.ACTIVE] or members
    # Les informations les plus récentes d'abord.
    ordered = sorted(active, key=lambda m: m.last_seen_at, reverse=True)

    types = [m.property_type for m in ordered if m.property_type != PropertyType.AUTRE]
    prop.property_type = max(set(types), key=types.count) if types else PropertyType.AUTRE
    prop.title = _first(ordered, "title")
    descriptions = [m.description for m in ordered if m.description]
    prop.description = max(descriptions, key=len) if descriptions else None
    for attr in ("living_area", "land_area", "rooms", "bedrooms", "dpe", "ges"):
        setattr(prop, attr, _first(ordered, attr))

    located = [m for m in ordered if m.lat is not None] or ordered
    for attr in ("city", "postal_code", "insee_code"):
        setattr(prop, attr, _first(located, attr))
    lat, lon = _first(located, "lat"), _first(located, "lon")
    if lat is not None and lon is not None and (prop.lat, prop.lon) != (lat, lon):
        prop.lat, prop.lon = lat, lon
        prop.location = _point(lat, lon)

    photos: list[str] = []
    for m in ordered:
        for url in m.photos or []:
            if url not in photos:
                photos.append(url)
    prop.photos = photos[:MAX_PHOTOS]

    detected = [features.detect(f"{m.title or ''}\n{m.description or ''}") for m in ordered]
    attributes = features.merge(*detected)
    if offers := sorted({str(m.attributes["offre"]) for m in members if m.attributes.get("offre")}):
        attributes["offre"] = offers[0]
    prop.attributes = attributes

    prop.is_active = any(m.status == ListingStatus.ACTIVE for m in members)
    prop.first_seen_at = min(m.first_seen_at for m in members)
    prop.last_seen_at = max(m.last_seen_at for m in members)

    prices = [m.price for m in active if m.price]
    new_price = min(prices) if prices else None
    if new_price != prop.price:
        if price_event and prop.price is not None and new_price is not None:
            prop.previous_price = prop.price
            prop.price_changed_at = now
        prop.price = new_price
        if new_price is not None:
            session.add(PropertyPrice(property_id=prop.id, price=new_price, observed_at=now))


# --- 4. Rapprochement des recherches --------------------------------------------------------


def facts(prop: Property) -> PropertyFacts:
    return PropertyFacts(
        property_type=prop.property_type,
        price=prop.price,
        living_area=float(prop.living_area) if prop.living_area is not None else None,
        land_area=float(prop.land_area) if prop.land_area is not None else None,
        rooms=prop.rooms,
        bedrooms=prop.bedrooms,
        postal_code=prop.postal_code,
        insee_code=prop.insee_code,
        lat=prop.lat,
        lon=prop.lon,
        dpe=prop.dpe,
        ges=prop.ges,
        text=f"{prop.title or ''}\n{prop.description or ''}",
        attributes=prop.attributes or {},
    )


def _sources_by_property(session: Session, ids: Iterable[int]) -> dict[int, set[int]]:
    out: dict[int, set[int]] = defaultdict(set)
    rows = session.execute(
        select(Listing.property_id, Listing.source_id).where(Listing.property_id.in_(list(ids)))
    )
    for property_id, source_id in rows:
        if property_id is not None:
            out[property_id].add(source_id)
    return out


def match_search(
    session: Session,
    search: Search,
    props: list[Property],
    now: datetime,
    stats: ProcessStats,
) -> None:
    try:
        criteria = SearchCriteria.model_validate(search.criteria)
    except ValidationError:
        log.warning("matching.invalid_criteria", search_id=search.id)
        return
    if not props:
        return
    ids = [p.id for p in props]
    existing = {
        m.property_id: m
        for m in session.scalars(
            select(SearchMatch).where(
                SearchMatch.search_id == search.id, SearchMatch.property_id.in_(ids)
            )
        )
    }
    sources = _sources_by_property(session, ids) if search.source_ids else {}
    for prop in props:
        result = evaluate(criteria, facts(prop))
        if search.source_ids and not (sources.get(prop.id, set()) & set(search.source_ids)):
            result.matched = False
        match = existing.get(prop.id)
        if result.matched:
            if match is None:
                session.add(
                    SearchMatch(
                        search_id=search.id,
                        property_id=prop.id,
                        to_check=result.to_check,
                        first_matched_at=now,
                        last_matched_at=now,
                    )
                )
                stats.matches_added += 1
            else:
                match.to_check = result.to_check
                match.last_matched_at = now
        elif match is not None:
            session.delete(match)
            stats.matches_removed += 1


def rematch(session: Session, property_ids: set[int], now: datetime, stats: ProcessStats) -> None:
    """Rapproche les biens modifiés des recherches actives, et recalcule entièrement les
    recherches dont les critères ont changé."""
    searches = list(session.scalars(select(Search).where(Search.active.is_(True))))
    changed = [s for s in searches if s.needs_rematch]
    if property_ids:
        props = list(session.scalars(select(Property).where(Property.id.in_(property_ids))))
        for search in searches:
            if not search.needs_rematch:
                match_search(session, search, props, now, stats)
    if changed:
        all_props = list(session.scalars(select(Property)))
        for search in changed:
            match_search(session, search, all_props, now, stats)
            search.needs_rematch = False
            search.last_checked_at = now
    session.flush()


# --- Orchestration --------------------------------------------------------------------------


def process_pending(
    session: Session,
    geocoder: Geocoder | None,
    photo_hasher: PhotoHasher | None,
    limit: int = 200,
    now: datetime | None = None,
) -> ProcessStats:
    """Traite un lot d'annonces en attente. À rappeler tant que `stats.listings == limit`."""
    now = now or datetime.now(UTC)
    stats = ProcessStats()
    pending = list(
        session.scalars(
            select(Listing)
            .where(Listing.needs_processing.is_(True))
            .order_by(Listing.id)
            .limit(limit)
        )
    )
    touched: set[int] = set()
    for listing in pending:
        try:
            geocode_listing(session, listing, geocoder)
        except GeocodingUnavailable as exc:
            log.warning("geocoding.unavailable", error=str(exc))
            stats.deferred = True
            break
        if photo_hasher and listing.photo_hash is None and listing.photos:
            listing.photo_hash = photo_hasher(listing.photos[0])
        prop, attached = attach_property(session, listing, stats)
        listing.needs_processing = False
        session.flush()
        refresh_property(session, prop, now, price_event=not attached)
        touched.add(prop.id)
        stats.listings += 1
    session.flush()
    rematch(session, touched, now, stats)
    return stats


def run_processing(
    session_factory: sessionmaker[Session], settings: Settings | None = None, batch: int = 200
) -> ProcessStats:
    """Traite toutes les annonces en attente (par lots), avec les vrais services en ligne."""
    settings = settings or get_settings()
    total = ProcessStats()
    with httpx.Client(
        timeout=min(settings.http_timeout_s, 15.0),
        follow_redirects=True,
        headers={"User-Agent": settings.http_user_agent},
    ) as client:
        geocoder = (
            CommuneGeocoder(client, settings.default_departement)
            if settings.geocoding_enabled
            else None
        )
        hasher = HttpPhotoHasher(client) if settings.photo_hash_enabled else None
        while True:
            with session_factory() as session:
                stats = process_pending(session, geocoder, hasher, limit=batch)
                session.commit()
            for name in _COUNTERS:
                setattr(total, name, getattr(total, name) + getattr(stats, name))
            total.deferred = total.deferred or stats.deferred
            if stats.deferred or stats.listings < batch:
                break
    if total.listings or total.matches_added or total.matches_removed:
        log.info(
            "properties.processed",
            listings=total.listings,
            new=total.new_properties,
            merged=total.merged,
            matches_added=total.matches_added,
            matches_removed=total.matches_removed,
            deferred=total.deferred,
        )
    return total
