"""Contrat commun des connecteurs de collecte.

Ajouter un site = écrire une classe `Connector`, la décorer avec `@register`, fournir des fixtures
de test. Le reste de l'application (planification, stockage, interface) ne change pas.
"""

import hashlib
import json
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from pydantic import BaseModel

from recherches_immo.core.config import Settings
from recherches_immo.domain.enums import PropertyType, SourceKind


@dataclass
class RawListing:
    """Annonce telle qu'extraite par un connecteur, avant stockage."""

    external_id: str
    url: str | None = None
    title: str | None = None
    description: str | None = None
    property_type: PropertyType = PropertyType.AUTRE
    price: int | None = None
    living_area: float | None = None
    land_area: float | None = None
    rooms: int | None = None
    bedrooms: int | None = None
    city: str | None = None
    postal_code: str | None = None
    dpe: str | None = None
    ges: str | None = None
    photos: list[str] = field(default_factory=list)
    published_at: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        data = asdict(self)
        data["property_type"] = self.property_type.value
        data["published_at"] = self.published_at.isoformat() if self.published_at else None
        return data

    def content_hash(self) -> str:
        blob = json.dumps(self.to_payload(), sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()


@dataclass
class ProcessedMessage:
    """E-mail traité pendant une collecte (journalisé dans la même transaction que les annonces)."""

    message_id: str
    sender: str | None
    subject: str | None
    received_at: datetime | None
    listings_found: int
    error: str | None = None


@dataclass
class CollectResult:
    listings: list[RawListing] = field(default_factory=list)
    messages: list[ProcessedMessage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class CollectContext:
    settings: Settings
    source_code: str
    # Indique si un e-mail a déjà été traité (évite de relire la boîte entière).
    is_message_processed: Callable[[str], bool] = lambda _mid: False
    # Mode test : limiter le volume (1 page, quelques e-mails) et ne rien écrire.
    dry_run: bool = False


class Connector(ABC):
    key: ClassVar[str]
    kind: ClassVar[SourceKind]
    label: ClassVar[str]
    description: ClassVar[str]
    config_model: ClassVar[type[BaseModel]]

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = self.config_model.model_validate(config)

    @classmethod
    def validate_config(cls, config: dict[str, Any]) -> dict[str, Any]:
        return cls.config_model.model_validate(config).model_dump(mode="json")

    @abstractmethod
    def collect(self, ctx: CollectContext) -> CollectResult:
        """Récupère les annonces. Lève une exception en cas d'échec global."""


class ConnectorError(Exception):
    """Erreur attendue (configuration, accès refusé…) avec un message lisible."""
