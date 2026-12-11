"""Modèle de données (SQLAlchemy 2)."""

from datetime import UTC, datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from recherches_immo.core.db import Base
from recherches_immo.domain.enums import (
    EmailStatus,
    JobStatus,
    JobTrigger,
    ListingStatus,
    PropertyStatus,
    PropertyType,
    Role,
    SourceKind,
)


def utcnow() -> datetime:
    return datetime.now(UTC)


def _enum(e: type, name: str) -> Enum:
    # Stocke la valeur (« maison ») plutôt que le nom (« MAISON »).
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role, "user_role"), default=Role.MEMBER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Incrémenté pour invalider toutes les sessions (changement de mot de passe, 2FA…).
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Source(TimestampMixin, Base):
    """Site ou canal de collecte. `connector` désigne l'implémentation dans le registre."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[SourceKind] = mapped_column(_enum(SourceKind, "source_kind"))
    connector: Mapped[str] = mapped_column(String(64))
    website: Mapped[str | None] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=240)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    notes: Mapped[str | None] = mapped_column(Text)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    auto_disabled: Mapped[bool] = mapped_column(Boolean, default=False)


class Search(TimestampMixin, Base):
    """Recherche enregistrée. `criteria` suit le schéma `SearchCriteria`."""

    __tablename__ = "searches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    criteria: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Fréquence de rapprochement annonces/recherche et d'envoi des alertes.
    check_interval_minutes: Mapped[int] = mapped_column(Integer, default=120)
    # None = toutes les sources actives.
    source_ids: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    notify: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Critères modifiés : le worker recalcule les biens correspondants.
    needs_rematch: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), index=True
    )

    owner: Mapped[User | None] = relationship()


class RawListing(Base):
    """Données brutes telles que collectées, conservées pour pouvoir les retraiter."""

    __tablename__ = "raw_listings"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Listing(Base):
    """Annonce normalisée (une par source), rattachée à un bien (`property_id`)."""

    __tablename__ = "listings"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(128))
    raw_listing_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_listings.id", ondelete="SET NULL")
    )
    url: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    property_type: Mapped[PropertyType] = mapped_column(
        _enum(PropertyType, "property_type"), default=PropertyType.AUTRE
    )
    price: Mapped[int | None] = mapped_column(Integer, index=True)
    living_area: Mapped[float | None] = mapped_column(Numeric(8, 2))
    land_area: Mapped[float | None] = mapped_column(Numeric(10, 2))
    rooms: Mapped[int | None] = mapped_column(Integer)
    bedrooms: Mapped[int | None] = mapped_column(Integer)
    city: Mapped[str | None] = mapped_column(String(120))
    postal_code: Mapped[str | None] = mapped_column(String(5), index=True)
    insee_code: Mapped[str | None] = mapped_column(String(5), index=True)
    location: Mapped[Any | None] = mapped_column(Geometry("POINT", srid=4326))
    # Coordonnées en clair (copie de `location`), pour le matching et la carte.
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    dpe: Mapped[str | None] = mapped_column(String(1))
    ges: Mapped[str | None] = mapped_column(String(1))
    photos: Mapped[list[str]] = mapped_column(JSONB, default=list)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[ListingStatus] = mapped_column(
        _enum(ListingStatus, "listing_status"), default=ListingStatus.ACTIVE
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    price_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    property_id: Mapped[int | None] = mapped_column(
        ForeignKey("properties.id", ondelete="SET NULL"), index=True
    )
    # Empreinte (dHash, 64 bits en hexadécimal) de la première photo, pour le dédoublonnage.
    photo_hash: Mapped[str | None] = mapped_column(String(16))
    # Nouvelle ou modifiée : à géocoder, rattacher à un bien et rapprocher des recherches.
    needs_processing: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), index=True
    )

    source: Mapped[Source] = relationship()
    property: Mapped["Property | None"] = relationship(back_populates="listings")
    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="listing", order_by="PriceHistory.observed_at", cascade="all, delete-orphan"
    )


class PriceHistory(Base):
    __tablename__ = "price_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), index=True
    )
    price: Mapped[int] = mapped_column(Integer)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    listing: Mapped[Listing] = relationship(back_populates="price_history")


class Property(Base):
    """Bien immobilier : regroupe les annonces d'un même bien publiées sur plusieurs sites."""

    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_type: Mapped[PropertyType] = mapped_column(
        _enum(PropertyType, "property_type"), default=PropertyType.AUTRE
    )
    title: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # Prix le plus bas parmi les annonces actives.
    price: Mapped[int | None] = mapped_column(Integer, index=True)
    previous_price: Mapped[int | None] = mapped_column(Integer)
    living_area: Mapped[float | None] = mapped_column(Numeric(8, 2))
    land_area: Mapped[float | None] = mapped_column(Numeric(10, 2))
    rooms: Mapped[int | None] = mapped_column(Integer)
    bedrooms: Mapped[int | None] = mapped_column(Integer)
    city: Mapped[str | None] = mapped_column(String(120))
    postal_code: Mapped[str | None] = mapped_column(String(5), index=True)
    insee_code: Mapped[str | None] = mapped_column(String(5), index=True)
    location: Mapped[Any | None] = mapped_column(Geometry("POINT", srid=4326))
    # Coordonnées en clair (copie de `location`), pour le matching et la carte.
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    dpe: Mapped[str | None] = mapped_column(String(1))
    ges: Mapped[str | None] = mapped_column(String(1))
    photos: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Caractéristiques détectées dans les textes (garage, chauffage, constructible…).
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[PropertyStatus] = mapped_column(
        _enum(PropertyStatus, "property_status"), default=PropertyStatus.NOUVEAU, index=True
    )
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_changed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    price_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    listings: Mapped[list[Listing]] = relationship(back_populates="property")
    price_history: Mapped[list["PropertyPrice"]] = relationship(
        order_by="PropertyPrice.observed_at", cascade="all, delete-orphan"
    )
    status_history: Mapped[list["PropertyStatusChange"]] = relationship(
        order_by="PropertyStatusChange.changed_at", cascade="all, delete-orphan"
    )
    notes: Mapped[list["PropertyNote"]] = relationship(
        order_by="PropertyNote.created_at", cascade="all, delete-orphan"
    )


class PropertyPrice(Base):
    __tablename__ = "property_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    price: Mapped[int] = mapped_column(Integer)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyStatusChange(Base):
    __tablename__ = "property_status_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[PropertyStatus] = mapped_column(_enum(PropertyStatus, "property_status"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User | None] = relationship()


class PropertyNote(TimestampMixin, Base):
    """Note d'un membre du foyer sur un bien (visible par tous, signée par son auteur)."""

    __tablename__ = "property_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)

    user: Mapped[User | None] = relationship()


class SearchMatch(Base):
    """Bien correspondant à une recherche. `to_check` : critères non vérifiables (info absente)."""

    __tablename__ = "search_matches"

    search_id: Mapped[int] = mapped_column(
        ForeignKey("searches.id", ondelete="CASCADE"), primary_key=True
    )
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    to_check: Mapped[list[str]] = mapped_column(JSONB, default=list)
    first_matched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_matched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GeoPlace(Base):
    """Cache du géocodage des communes (« nom normalisé|code postal »), y compris les échecs."""

    __tablename__ = "geo_places"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    found: Mapped[bool] = mapped_column(Boolean)
    insee_code: Mapped[str | None] = mapped_column(String(5))
    name: Mapped[str | None] = mapped_column(String(120))
    postal_code: Mapped[str | None] = mapped_column(String(5))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TrustedDevice(Base):
    """Appareil de confiance : le code TOTP n'y est redemandé que tous les X jours."""

    __tablename__ = "trusted_devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Empreinte SHA-256 du jeton stocké dans le cookie (le jeton lui-même n'est pas conservé).
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(200))
    # Révocation automatique si le mot de passe ou la 2FA changent (users.token_version).
    token_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    totp_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProcessedEmail(Base):
    """Journal des e-mails d'alerte déjà traités : rend la lecture IMAP idempotente."""

    __tablename__ = "processed_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(String(512), unique=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    sender: Mapped[str | None] = mapped_column(String(255))
    subject: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[EmailStatus] = mapped_column(_enum(EmailStatus, "email_status"))
    listings_found: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class JobRun(Base):
    """Journal d'exécution des tâches planifiées ou manuelles."""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(64), index=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    trigger: Mapped[JobTrigger] = mapped_column(_enum(JobTrigger, "job_trigger"))
    status: Mapped[JobStatus] = mapped_column(_enum(JobStatus, "job_status"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)

    source: Mapped[Source | None] = relationship()


class JobRequest(Base):
    """File de demandes d'exécution manuelle (« Lancer maintenant ») lue par le worker.

    L'API et le worker sont deux processus : la base sert de file d'attente.
    """

    __tablename__ = "job_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(64))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    picked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AppSetting(Base):
    """Paramètres modifiables depuis l'interface (fréquence des rapports, etc.)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
