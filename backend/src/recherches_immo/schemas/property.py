from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from recherches_immo.domain.enums import ListingStatus, PropertyStatus, PropertyType
from recherches_immo.schemas.common import ORMModel


class PropertySummary(BaseModel):
    """Carte d'un bien dans les résultats."""

    id: int
    property_type: PropertyType
    title: str | None
    price: int | None
    previous_price: int | None
    price_changed_at: datetime | None
    living_area: float | None
    land_area: float | None
    rooms: int | None
    bedrooms: int | None
    city: str | None
    postal_code: str | None
    lat: float | None
    lon: float | None
    photo: str | None
    status: PropertyStatus
    is_active: bool
    first_seen_at: datetime
    last_seen_at: datetime
    sources_count: int = 0
    notes_count: int = 0
    # Points « à vérifier » pour la recherche filtrée (vide sans filtre de recherche).
    to_check: list[str] = []
    offer: str | None = None


class PropertyPage(BaseModel):
    total: int
    items: list[PropertySummary]
    # Nombre de biens par statut, avec les mêmes filtres (pour les onglets).
    counts: dict[str, int]


class MapPoint(BaseModel):
    id: int
    lat: float
    lon: float
    price: int | None
    status: PropertyStatus
    property_type: PropertyType
    title: str | None


class PropertyListingOut(BaseModel):
    id: int
    source_id: int
    source_name: str
    url: str | None
    title: str | None
    price: int | None
    status: ListingStatus
    first_seen_at: datetime
    last_seen_at: datetime
    price_changed_at: datetime | None


class PricePointOut(ORMModel):
    price: int
    observed_at: datetime


class StatusChangeOut(BaseModel):
    status: PropertyStatus
    user_name: str | None
    changed_at: datetime


class NoteOut(BaseModel):
    id: int
    user_id: int | None
    user_name: str | None
    body: str
    created_at: datetime
    updated_at: datetime


class MatchOut(BaseModel):
    search_id: int
    search_name: str
    to_check: list[str]
    first_matched_at: datetime


class PropertyDetail(PropertySummary):
    description: str | None
    dpe: str | None
    ges: str | None
    insee_code: str | None
    photos: list[str]
    attributes: dict[str, Any]
    status_changed_at: datetime | None
    status_changed_by: str | None
    listings: list[PropertyListingOut]
    price_history: list[PricePointOut]
    status_history: list[StatusChangeOut]
    notes: list[NoteOut]
    matches: list[MatchOut]


class StatusIn(BaseModel):
    status: PropertyStatus


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
