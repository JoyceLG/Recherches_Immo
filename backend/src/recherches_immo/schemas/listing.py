from datetime import datetime

from recherches_immo.domain.enums import ListingStatus, PropertyType
from recherches_immo.schemas.common import ORMModel


class PricePoint(ORMModel):
    price: int
    observed_at: datetime


class ListingOut(ORMModel):
    id: int
    source_id: int
    external_id: str
    url: str | None
    title: str | None
    property_type: PropertyType
    price: int | None
    living_area: float | None
    land_area: float | None
    rooms: int | None
    bedrooms: int | None
    city: str | None
    postal_code: str | None
    photos: list[str]
    status: ListingStatus
    first_seen_at: datetime
    last_seen_at: datetime
    price_changed_at: datetime | None


class ListingDetail(ListingOut):
    description: str | None
    dpe: str | None
    ges: str | None
    attributes: dict[str, object]
    price_history: list[PricePoint]
