"""Registre des connecteurs disponibles."""

from recherches_immo.connectors.base import Connector

_REGISTRY: dict[str, type[Connector]] = {}


def register[C: type[Connector]](cls: C) -> C:
    if cls.key in _REGISTRY:
        raise ValueError(f"Connecteur déjà enregistré : {cls.key}")
    _REGISTRY[cls.key] = cls
    return cls


def get_connector(key: str) -> type[Connector]:
    _load_builtin()
    try:
        return _REGISTRY[key]
    except KeyError as exc:
        raise KeyError(f"Connecteur inconnu : {key}") from exc


def all_connectors() -> list[type[Connector]]:
    _load_builtin()
    return sorted(_REGISTRY.values(), key=lambda c: c.key)


def _load_builtin() -> None:
    # Import paresseux : chaque module s'enregistre à l'import.
    from recherches_immo.connectors import email_alerts, scrapers  # noqa: F401
