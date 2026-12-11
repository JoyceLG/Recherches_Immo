"""Biens : résultats (liste, carte), fiche, suivi commun du foyer et notes."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import ColumnElement, and_, distinct, func, or_, select
from sqlalchemy.orm import selectinload

from recherches_immo.api.deps import CurrentUser, DbSession
from recherches_immo.domain.enums import PropertyStatus, PropertyType, Role
from recherches_immo.domain.models import (
    Listing,
    Property,
    PropertyNote,
    PropertyStatusChange,
    Search,
    SearchMatch,
    User,
)
from recherches_immo.schemas.property import (
    MapPoint,
    MatchOut,
    NoteIn,
    NoteOut,
    PricePointOut,
    PropertyDetail,
    PropertyListingOut,
    PropertyPage,
    PropertySummary,
    StatusChangeOut,
    StatusIn,
)

router = APIRouter(prefix="/properties", tags=["properties"])

Sort = Literal["recent", "price_asc", "price_desc", "price_drop"]

_SOURCES_COUNT = (
    select(func.count(distinct(Listing.source_id)))
    .where(Listing.property_id == Property.id)
    .correlate(Property)
    .scalar_subquery()
)
_NOTES_COUNT = (
    select(func.count(PropertyNote.id))
    .where(PropertyNote.property_id == Property.id)
    .correlate(Property)
    .scalar_subquery()
)


def _statuses(raw: str | None) -> list[PropertyStatus]:
    if not raw:
        return []
    try:
        return [PropertyStatus(s.strip()) for s in raw.split(",") if s.strip()]
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Statut inconnu.") from exc


def _filters(
    search_id: int | None,
    property_type: PropertyType | None,
    q: str | None,
    include_inactive: bool,
) -> list[ColumnElement[bool]]:
    conds: list[ColumnElement[bool]] = []
    if search_id is not None:
        conds.append(
            Property.id.in_(
                select(SearchMatch.property_id).where(SearchMatch.search_id == search_id)
            )
        )
    if property_type is not None:
        conds.append(Property.property_type == property_type)
    if q:
        pattern = f"%{q}%"
        conds.append(
            or_(
                Property.title.ilike(pattern),
                Property.city.ilike(pattern),
                Property.postal_code.ilike(pattern),
                Property.description.ilike(pattern),
            )
        )
    if not include_inactive:
        conds.append(Property.is_active.is_(True))
    return conds


def _summary(
    prop: Property, sources: int = 0, notes: int = 0, to_check: list[str] | None = None
) -> dict[str, Any]:
    return {
        "id": prop.id,
        "property_type": prop.property_type,
        "title": prop.title,
        "price": prop.price,
        "previous_price": prop.previous_price,
        "price_changed_at": prop.price_changed_at,
        "living_area": float(prop.living_area) if prop.living_area is not None else None,
        "land_area": float(prop.land_area) if prop.land_area is not None else None,
        "rooms": prop.rooms,
        "bedrooms": prop.bedrooms,
        "city": prop.city,
        "postal_code": prop.postal_code,
        "lat": prop.lat,
        "lon": prop.lon,
        "photo": prop.photos[0] if prop.photos else None,
        "status": prop.status,
        "is_active": prop.is_active,
        "first_seen_at": prop.first_seen_at,
        "last_seen_at": prop.last_seen_at,
        "sources_count": sources,
        "notes_count": notes,
        "to_check": to_check or [],
        "offer": (prop.attributes or {}).get("offre"),
    }


@router.get("", response_model=PropertyPage)
def list_properties(
    db: DbSession,
    _user: CurrentUser,
    search_id: int | None = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=200)] = None,
    property_type: PropertyType | None = None,
    q: str | None = Query(default=None, max_length=100),
    sort: Sort = "recent",
    include_inactive: bool = False,
    limit: int = Query(default=24, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PropertyPage:
    conds = _filters(search_id, property_type, q, include_inactive)
    counts = {
        s.value: n
        for s, n in db.execute(
            select(Property.status, func.count()).where(*conds).group_by(Property.status)
        )
    }
    statuses = _statuses(status_filter)
    if statuses:
        conds.append(Property.status.in_(statuses))

    to_check_col: Any = SearchMatch.to_check if search_id is not None else None
    stmt = select(Property, _SOURCES_COUNT, _NOTES_COUNT)
    if search_id is not None:
        stmt = select(Property, _SOURCES_COUNT, _NOTES_COUNT, to_check_col).join(
            SearchMatch,
            and_(SearchMatch.property_id == Property.id, SearchMatch.search_id == search_id),
        )
    stmt = stmt.where(*conds)
    total = db.scalar(select(func.count()).select_from(Property).where(*conds)) or 0
    order: tuple[Any, ...] = {
        "recent": (Property.first_seen_at.desc(), Property.id.desc()),
        "price_asc": (Property.price.asc().nulls_last(), Property.id.desc()),
        "price_desc": (Property.price.desc().nulls_last(), Property.id.desc()),
        "price_drop": (Property.price_changed_at.desc().nulls_last(), Property.id.desc()),
    }[sort]
    rows = db.execute(stmt.order_by(*order).limit(limit).offset(offset)).all()
    items = [
        PropertySummary(**_summary(row[0], row[1], row[2], row[3] if len(row) > 3 else None))
        for row in rows
    ]
    return PropertyPage(total=total, items=items, counts=counts)


@router.get("/map", response_model=list[MapPoint])
def map_points(
    db: DbSession,
    _user: CurrentUser,
    search_id: int | None = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=200)] = None,
    property_type: PropertyType | None = None,
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = False,
) -> list[MapPoint]:
    conds = _filters(search_id, property_type, q, include_inactive)
    if statuses := _statuses(status_filter):
        conds.append(Property.status.in_(statuses))
    rows = db.scalars(
        select(Property)
        .where(*conds, Property.lat.is_not(None), Property.lon.is_not(None))
        .order_by(Property.first_seen_at.desc())
        .limit(2000)
    )
    return [
        MapPoint(
            id=p.id,
            lat=p.lat,
            lon=p.lon,
            price=p.price,
            status=p.status,
            property_type=p.property_type,
            title=p.title,
        )
        for p in rows
        if p.lat is not None and p.lon is not None
    ]


def _get(db: DbSession, property_id: int) -> Property:
    prop = db.scalar(
        select(Property)
        .options(
            selectinload(Property.listings).selectinload(Listing.source),
            selectinload(Property.price_history),
            selectinload(Property.status_history).selectinload(PropertyStatusChange.user),
            selectinload(Property.notes).selectinload(PropertyNote.user),
        )
        .where(Property.id == property_id)
    )
    if prop is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bien introuvable.")
    return prop


def _detail(db: DbSession, prop: Property) -> PropertyDetail:
    matches = db.execute(
        select(SearchMatch, Search.name)
        .join(Search, Search.id == SearchMatch.search_id)
        .where(SearchMatch.property_id == prop.id)
        .order_by(Search.name)
    ).all()
    changed_by = db.get(User, prop.status_changed_by) if prop.status_changed_by else None
    listings = sorted(prop.listings, key=lambda m: m.first_seen_at)
    return PropertyDetail(
        **_summary(prop, len({m.source_id for m in listings}), len(prop.notes)),
        description=prop.description,
        dpe=prop.dpe,
        ges=prop.ges,
        insee_code=prop.insee_code,
        photos=prop.photos or [],
        attributes=prop.attributes or {},
        status_changed_at=prop.status_changed_at,
        status_changed_by=changed_by.display_name if changed_by else None,
        listings=[
            PropertyListingOut(
                id=m.id,
                source_id=m.source_id,
                source_name=m.source.name,
                url=m.url,
                title=m.title,
                price=m.price,
                status=m.status,
                first_seen_at=m.first_seen_at,
                last_seen_at=m.last_seen_at,
                price_changed_at=m.price_changed_at,
            )
            for m in listings
        ],
        price_history=[PricePointOut.model_validate(p) for p in prop.price_history],
        status_history=[
            StatusChangeOut(
                status=c.status,
                user_name=c.user.display_name if c.user else None,
                changed_at=c.changed_at,
            )
            for c in prop.status_history
        ],
        notes=[_note(n) for n in prop.notes],
        matches=[
            MatchOut(
                search_id=m.search_id,
                search_name=name,
                to_check=m.to_check or [],
                first_matched_at=m.first_matched_at,
            )
            for m, name in matches
        ],
    )


def _note(n: PropertyNote) -> NoteOut:
    return NoteOut(
        id=n.id,
        user_id=n.user_id,
        user_name=n.user.display_name if n.user else None,
        body=n.body,
        created_at=n.created_at,
        updated_at=n.updated_at,
    )


@router.get("/{property_id}", response_model=PropertyDetail)
def get_property(property_id: int, db: DbSession, _user: CurrentUser) -> PropertyDetail:
    return _detail(db, _get(db, property_id))


@router.patch("/{property_id}/status", response_model=PropertyDetail)
def set_status(
    property_id: int, body: StatusIn, db: DbSession, user: CurrentUser
) -> PropertyDetail:
    prop = _get(db, property_id)
    if body.status != prop.status:
        now = datetime.now(UTC)
        prop.status = body.status
        prop.status_changed_at = now
        prop.status_changed_by = user.id
        prop.status_history.append(
            PropertyStatusChange(status=body.status, user_id=user.id, changed_at=now)
        )
        db.commit()
        prop = _get(db, property_id)
    return _detail(db, prop)


@router.post("/{property_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_note(property_id: int, body: NoteIn, db: DbSession, user: CurrentUser) -> NoteOut:
    if db.get(Property, property_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bien introuvable.")
    note = PropertyNote(property_id=property_id, user_id=user.id, body=body.body.strip())
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note(note)


def _own_note(db: DbSession, property_id: int, note_id: int, user: User) -> PropertyNote:
    note = db.get(PropertyNote, note_id)
    if note is None or note.property_id != property_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note introuvable.")
    if note.user_id != user.id and user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Note d'un autre membre.")
    return note


@router.patch("/{property_id}/notes/{note_id}", response_model=NoteOut)
def edit_note(
    property_id: int, note_id: int, body: NoteIn, db: DbSession, user: CurrentUser
) -> NoteOut:
    note = _own_note(db, property_id, note_id, user)
    note.body = body.body.strip()
    db.commit()
    db.refresh(note)
    return _note(note)


@router.delete("/{property_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(property_id: int, note_id: int, db: DbSession, user: CurrentUser) -> None:
    db.delete(_own_note(db, property_id, note_id, user))
    db.commit()
