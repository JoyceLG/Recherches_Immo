"""Géocodage des annonces à la commune.

Les annonces donnent rarement une adresse : on situe le bien au centre de sa commune.

1. Avec un code postal : communes de ce code postal (geo.api.gouv.fr), puis comparaison des
   noms. Les anciennes communes fusionnées (Martigné-Briand → Terranjou) sont retrouvées par
   le géocodeur d'adresses de la Géoplateforme, qui connaît leur nom.
2. Sans code postal : recherche par nom ; en cas d'homonymes, le département par défaut
   (`DEFAULT_DEPARTEMENT`, le 49) est privilégié. Un nom ambigu hors de ce département n'est
   pas géocodé plutôt que mal placé.

Les résultats, y compris les échecs, sont mis en cache dans `geo_places`.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
from sqlalchemy.orm import Session

from recherches_immo.domain.models import GeoPlace

GEO_API = "https://geo.api.gouv.fr"
GEOPF_SEARCH = "https://data.geopf.fr/geocodage/search"
NEGATIVE_CACHE_DAYS = 30
_COMMUNE_FIELDS = "nom,code,codesPostaux,centre,codeDepartement"


class GeocodingUnavailable(Exception):
    """Service de géocodage injoignable : réessayer plus tard (rien n'est mis en cache)."""


@dataclass(frozen=True)
class Place:
    insee_code: str
    name: str
    postal_code: str | None
    lat: float
    lon: float


class Geocoder(Protocol):
    def locate(self, city: str | None, postal_code: str | None) -> Place | None: ...


def normalize_name(name: str | None) -> str:
    """« Mûrs-Erigné », « MURS ERIGNE » et « Murs Érigné » → « murs erigne »."""
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    text = re.sub(r"\bste\b", "sainte", text)
    return re.sub(r"\bst\b", "saint", text)


def place_key(city: str | None, postal_code: str | None) -> str:
    return f"{normalize_name(city)}|{postal_code or ''}"[:160]


class CommuneGeocoder:
    def __init__(self, client: httpx.Client, default_departement: str | None = None) -> None:
        self.client = client
        self.default_departement = default_departement

    # --- Accès aux API ----------------------------------------------------------------------

    def _get(self, url: str, params: dict[str, Any]) -> Any:
        try:
            resp = self.client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise GeocodingUnavailable(f"{type(exc).__name__} sur {url}") from exc
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise GeocodingUnavailable(f"HTTP {resp.status_code} sur {url}")
        return resp.json()

    def _communes(self, **params: Any) -> list[dict[str, Any]]:
        data = self._get(f"{GEO_API}/communes", {"fields": _COMMUNE_FIELDS, **params})
        return [c for c in (data or []) if (c.get("centre") or {}).get("coordinates")]

    def _commune(self, insee: str) -> dict[str, Any] | None:
        data = self._get(f"{GEO_API}/communes/{insee}", {"fields": _COMMUNE_FIELDS})
        return data if data and (data.get("centre") or {}).get("coordinates") else None

    def _old_commune_insee(self, name: str, postal_code: str | None) -> str | None:
        """Code INSEE de la commune actuelle d'une ancienne commune (fusion)."""
        query = f"{name} {postal_code}" if postal_code else name
        data = self._get(GEOPF_SEARCH, {"q": query, "limit": 10}) or {}
        for feature in data.get("features") or []:
            props = feature.get("properties") or {}
            citycode = str(props.get("citycode") or "")
            if not citycode:
                continue
            if postal_code and props.get("postcode") != postal_code:
                continue
            outside = self.default_departement and not citycode.startswith(self.default_departement)
            if not postal_code and outside:
                continue
            if name in (normalize_name(props.get("oldcity")), normalize_name(props.get("city"))):
                return str(citycode)
        return None

    # --- Géocodage --------------------------------------------------------------------------

    def locate(self, city: str | None, postal_code: str | None) -> Place | None:
        name = normalize_name(city)
        if postal_code:
            communes = self._communes(codePostal=postal_code)
            if name:
                exact = [c for c in communes if normalize_name(c["nom"]) == name]
                if exact:
                    return _place(exact[0], postal_code)
                insee = self._old_commune_insee(name, postal_code)
                if insee:
                    found = next((c for c in communes if c["code"] == insee), None)
                    found = found or self._commune(insee)
                    if found:
                        return _place(found, postal_code)
            # Code postal d'une seule commune : la ville importe peu.
            return _place(communes[0], postal_code) if len(communes) == 1 else None
        if not name:
            return None
        communes = self._communes(nom=city, boost="population", limit=10)
        exact = [c for c in communes if normalize_name(c["nom"]) == name]
        local = [c for c in exact if c.get("codeDepartement") == self.default_departement]
        if local:
            return _place(local[0], None)
        if len(exact) == 1:
            return _place(exact[0], None)
        if exact:
            return None  # homonymes hors du département par défaut : trop ambigu
        insee = self._old_commune_insee(name, None)
        commune = self._commune(insee) if insee else None
        return _place(commune, None) if commune else None


def _place(commune: dict[str, Any], postal_code: str | None) -> Place:
    lon, lat = commune["centre"]["coordinates"][:2]
    codes = commune.get("codesPostaux") or []
    return Place(
        insee_code=commune["code"],
        name=commune["nom"],
        postal_code=postal_code or (codes[0] if len(codes) == 1 else None),
        lat=float(lat),
        lon=float(lon),
    )


def cached_locate(
    session: Session,
    geocoder: Geocoder,
    city: str | None,
    postal_code: str | None,
    now: datetime | None = None,
) -> Place | None:
    """Géocodage avec cache en base. Lève GeocodingUnavailable si le service est en panne."""
    if not normalize_name(city) and not postal_code:
        return None
    now = now or datetime.now(UTC)
    key = place_key(city, postal_code)
    row = session.get(GeoPlace, key)
    if row is not None:
        if row.found and row.insee_code and row.lat is not None and row.lon is not None:
            return Place(row.insee_code, row.name or "", row.postal_code, row.lat, row.lon)
        if not row.found and now - row.resolved_at < timedelta(days=NEGATIVE_CACHE_DAYS):
            return None
    place = geocoder.locate(city, postal_code)
    if row is None:
        row = GeoPlace(key=key)
        session.add(row)
    row.found = place is not None
    row.resolved_at = now
    row.insee_code = place.insee_code if place else None
    row.name = place.name if place else None
    row.postal_code = place.postal_code if place else None
    row.lat = place.lat if place else None
    row.lon = place.lon if place else None
    session.flush()
    return place
