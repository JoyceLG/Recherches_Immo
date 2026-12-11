"""Énumérations métier."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class PropertyType(StrEnum):
    MAISON = "maison"
    TERRAIN = "terrain"
    APPARTEMENT = "appartement"
    IMMEUBLE = "immeuble"
    AUTRE = "autre"


class SourceKind(StrEnum):
    EMAIL_ALERT = "email_alert"
    SCRAPER = "scraper"
    API = "api"


class PropertyStatus(StrEnum):
    """Suivi d'un bien par le foyer (statut commun à tous les membres)."""

    NOUVEAU = "nouveau"
    A_CONSULTER = "a_consulter"
    FAVORI = "favori"
    CONTACTE = "contacte"
    VISITE = "visite"
    OFFRE = "offre"
    ECARTE = "ecarte"


class ListingStatus(StrEnum):
    ACTIVE = "active"
    REMOVED = "removed"


class JobStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class JobTrigger(StrEnum):
    SCHEDULE = "schedule"
    MANUAL = "manual"


class EmailStatus(StrEnum):
    PROCESSED = "processed"
    UNRECOGNIZED = "unrecognized"
    ERROR = "error"
