from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from recherches_immo.api.deps import CurrentUser, DbSession
from recherches_immo.domain.enums import PropertyType
from recherches_immo.domain.models import Listing
from recherches_immo.schemas.listing import ListingDetail, ListingOut

router = APIRouter(prefix="/listings", tags=["listings"])


class ListingPage(BaseModel):
    total: int
    items: list[ListingOut]


@router.get("", response_model=ListingPage)
def list_listings(
    db: DbSession,
    _user: CurrentUser,
    source_id: int | None = None,
    property_type: PropertyType | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ListingPage:
    stmt = select(Listing)
    if source_id is not None:
        stmt = stmt.where(Listing.source_id == source_id)
    if property_type is not None:
        stmt = stmt.where(Listing.property_type == property_type)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                Listing.title.ilike(pattern),
                Listing.city.ilike(pattern),
                Listing.postal_code.ilike(pattern),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Listing.first_seen_at.desc()).limit(limit).offset(offset))
    return ListingPage(total=total, items=[ListingOut.model_validate(r) for r in rows])


@router.get("/{listing_id}", response_model=ListingDetail)
def get_listing(listing_id: int, db: DbSession, _user: CurrentUser) -> Listing:
    listing = db.scalar(
        select(Listing).options(selectinload(Listing.price_history)).where(Listing.id == listing_id)
    )
    if listing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Annonce introuvable.")
    return listing
