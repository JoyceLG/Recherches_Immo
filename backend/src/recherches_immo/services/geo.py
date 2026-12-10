"""Référentiel des communes (API Découpage administratif, geo.api.gouv.fr)."""

from dataclasses import dataclass

import httpx

from recherches_immo.core.config import get_settings

GEO_API = "https://geo.api.gouv.fr"


@dataclass
class Commune:
    insee: str
    name: str
    postal_codes: list[str]
    departement: str | None
    lat: float | None
    lon: float | None


def search_communes(
    query: str, limit: int = 8, transport: httpx.BaseTransport | None = None
) -> list[Commune]:
    query = query.strip()
    if not query:
        return []
    params: dict[str, str | int] = {
        "fields": "nom,code,codesPostaux,centre,codeDepartement",
        "boost": "population",
        "limit": limit,
    }
    if query.isdigit() and len(query) == 5:
        params["codePostal"] = query
    else:
        params["nom"] = query
    settings = get_settings()
    with httpx.Client(
        timeout=settings.http_timeout_s,
        headers={"User-Agent": settings.http_user_agent},
        transport=transport,
    ) as client:
        resp = client.get(f"{GEO_API}/communes", params=params)
        resp.raise_for_status()
        data = resp.json()
    communes = []
    for item in data:
        coords = (item.get("centre") or {}).get("coordinates") or [None, None]
        communes.append(
            Commune(
                insee=item["code"],
                name=item["nom"],
                postal_codes=item.get("codesPostaux") or [],
                departement=item.get("codeDepartement"),
                lon=coords[0],
                lat=coords[1],
            )
        )
    return communes
