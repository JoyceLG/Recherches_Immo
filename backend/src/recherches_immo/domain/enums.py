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
