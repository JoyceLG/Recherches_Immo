"""Sources initiales (désactivées : à activer après création des alertes sur chaque portail)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.domain.enums import SourceKind
from recherches_immo.domain.models import Source

_TODO_REGEX = (
    "Parser générique : après réception d'un premier e-mail d'alerte, renseigner la regex des "
    "liens d'annonce (voir docs/sources.md)."
)

INITIAL_SOURCES: list[dict[str, Any]] = [
    {
        "code": "email_leboncoin",
        "name": "Leboncoin (alertes e-mail)",
        "website": "https://www.leboncoin.fr",
        "config": {"parser": "leboncoin", "sender_filters": ["leboncoin.fr"]},
    },
    {
        "code": "email_seloger",
        "name": "SeLoger (alertes e-mail)",
        "website": "https://www.seloger.com",
        "config": {"parser": "seloger", "sender_filters": ["seloger.com"]},
    },
    {
        "code": "email_bienici",
        "name": "Bien'ici (alertes e-mail)",
        "website": "https://www.bienici.com",
        "config": {"parser": "generic", "sender_filters": ["bienici.com"]},
        "notes": _TODO_REGEX,
    },
    {
        "code": "email_logicimmo",
        "name": "Logic-Immo (alertes e-mail)",
        "website": "https://www.logic-immo.com",
        "config": {"parser": "generic", "sender_filters": ["logic-immo.com"]},
        "notes": _TODO_REGEX,
    },
    {
        "code": "email_ouestfrance",
        "name": "Ouest-France Immo (alertes e-mail)",
        "website": "https://www.ouestfrance-immo.com",
        "config": {"parser": "generic", "sender_filters": ["ouestfrance-immo.com"]},
        "notes": _TODO_REGEX,
    },
    {
        "code": "email_figaro",
        "name": "Figaro Immobilier (alertes e-mail)",
        "website": "https://immobilier.lefigaro.fr",
        "config": {"parser": "generic", "sender_filters": ["lefigaro.fr"]},
        "notes": _TODO_REGEX,
    },
    {
        "code": "email_greenacres",
        "name": "Green-Acres (alertes e-mail)",
        "website": "https://www.green-acres.fr",
        "config": {"parser": "generic", "sender_filters": ["green-acres.com", "green-acres.fr"]},
        "notes": _TODO_REGEX,
    },
]


def seed_sources(session: Session) -> int:
    """Crée les sources manquantes (n'écrase jamais une source existante)."""
    existing = set(session.scalars(select(Source.code)))
    created = 0
    for spec in INITIAL_SOURCES:
        if spec["code"] in existing:
            continue
        session.add(
            Source(
                kind=SourceKind.EMAIL_ALERT,
                connector="email_alert",
                enabled=False,
                interval_minutes=60,
                **spec,
            )
        )
        created += 1
    session.flush()
    return created
