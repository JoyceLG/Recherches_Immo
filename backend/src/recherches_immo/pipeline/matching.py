"""Rapprochement d'un bien avec les critères d'une recherche.

Règle du foyer (cadrage du lot 2) : si l'annonce ne permet pas de vérifier un critère (DPE
inconnu, surface du terrain absente…), le bien est gardé avec la mention « à vérifier ». Il
n'est écarté que si une information connue contredit un critère.
"""

import math
from dataclasses import dataclass, field
from typing import Any

from recherches_immo.domain.enums import PropertyType
from recherches_immo.pipeline.features import fold
from recherches_immo.schemas.criteria import (
    SearchCriteria,
    ZoneCommunes,
    ZoneDepartements,
    ZoneRadius,
)

ENERGY_ORDER = "ABCDEFG"

FEATURE_LABELS = {
    "garage": "Garage",
    "piscine": "Piscine",
    "plain_pied": "Plain-pied",
    "sous_sol": "Sous-sol",
    "assainissement_collectif": "Tout-à-l'égout",
    "jardin": "Jardin",
}
HEATING_LABELS = {
    "gaz": "gaz",
    "electrique": "électrique",
    "pompe_a_chaleur": "pompe à chaleur",
    "fioul": "fioul",
    "bois": "bois",
}


@dataclass
class PropertyFacts:
    property_type: PropertyType
    price: int | None = None
    living_area: float | None = None
    land_area: float | None = None
    rooms: int | None = None
    bedrooms: int | None = None
    postal_code: str | None = None
    insee_code: str | None = None
    lat: float | None = None
    lon: float | None = None
    dpe: str | None = None
    ges: str | None = None
    text: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class MatchResult:
    matched: bool
    to_check: list[str] = field(default_factory=list)
    reason: str | None = None  # premier critère non rempli, si non retenu


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class _Eval:
    def __init__(self) -> None:
        self.to_check: list[str] = []
        self.reason: str | None = None

    def fail(self, reason: str) -> None:
        if self.reason is None:
            self.reason = reason

    def unknown(self, label: str) -> None:
        if label not in self.to_check:
            self.to_check.append(label)

    def range(
        self, value: float | None, lo: float | None, hi: float | None, label: str, unknown: str
    ) -> None:
        if lo is None and hi is None:
            return
        if value is None:
            self.unknown(unknown)
        elif (lo is not None and value < lo) or (hi is not None and value > hi):
            self.fail(f"{label} hors critères")

    def minimum(self, value: int | None, lo: int | None, label: str) -> None:
        if lo is None:
            return
        if value is None:
            self.unknown(f"{label} inconnu")
        elif value < lo:
            self.fail(f"{label} insuffisant")


def _zone(ev: _Eval, c: SearchCriteria, p: PropertyFacts) -> None:
    zone = c.zone
    if isinstance(zone, ZoneCommunes):
        if p.insee_code is None and p.postal_code is None:
            ev.unknown("Localisation inconnue")
        elif not (
            (p.insee_code and p.insee_code in zone.insee_codes)
            or (p.postal_code and p.postal_code in zone.postal_codes)
        ):
            # Code postal connu mais commune non géocodée : on ne peut pas trancher.
            if p.insee_code is None and zone.insee_codes and not zone.postal_codes:
                ev.unknown("Commune à vérifier")
            else:
                ev.fail("Commune hors zone")
    elif isinstance(zone, ZoneRadius):
        if p.lat is None or p.lon is None:
            ev.unknown("Localisation inconnue")
        elif distance_km(zone.lat, zone.lon, p.lat, p.lon) > zone.radius_km:
            ev.fail("Hors du rayon")
    elif isinstance(zone, ZoneDepartements):
        code = p.insee_code or p.postal_code
        if code is None:
            ev.unknown("Localisation inconnue")
        elif not any(code.startswith(d) for d in zone.codes):
            ev.fail("Département hors zone")


def _energy(ev: _Eval, c: SearchCriteria, p: PropertyFacts) -> None:
    e = c.energy
    for value, maximum, label in ((p.dpe, e.dpe_max, "DPE"), (p.ges, e.ges_max, "GES")):
        if maximum is None:
            continue
        if value is None or value.upper() not in ENERGY_ORDER:
            if e.include_unknown:
                ev.unknown(f"{label} inconnu")
            else:
                ev.fail(f"{label} inconnu")
        elif ENERGY_ORDER.index(value.upper()) > ENERGY_ORDER.index(maximum):
            ev.fail(f"{label} trop élevé")
    if e.exclude_works and p.attributes.get("works"):
        ev.fail("Travaux à prévoir")
    if e.year_built_min is not None:
        year = p.attributes.get("year_built")
        if year is None:
            ev.unknown("Année de construction inconnue")
        elif year < e.year_built_min:
            ev.fail("Construction trop ancienne")


def _land(ev: _Eval, c: SearchCriteria, p: PropertyFacts, is_land: bool) -> None:
    land = c.land
    ev.range(p.land_area, land.area.min, land.area.max, "Terrain", "Surface du terrain inconnue")
    if not is_land:
        return
    for flag, key, label in (
        (land.buildable, "buildable", "Constructible"),
        (land.serviced, "serviced", "Viabilisé"),
    ):
        if flag is None:
            continue
        known = p.attributes.get(key)
        if known is None:
            ev.unknown(f"{label} ?")
        elif known != flag:
            ev.fail(f"{label} : non")
    if land.plu_zones:
        ev.unknown("Zone PLU à vérifier")


def evaluate(criteria: SearchCriteria, p: PropertyFacts) -> MatchResult:
    ev = _Eval()
    if p.property_type == PropertyType.AUTRE:
        ev.unknown("Type de bien à vérifier")
    elif p.property_type not in criteria.property_types:
        return MatchResult(False, reason="Type de bien")

    _zone(ev, criteria, p)
    ev.range(p.price, criteria.price.min, criteria.price.max, "Prix", "Prix inconnu")
    is_land = p.property_type == PropertyType.TERRAIN
    if not is_land:
        ev.range(
            p.living_area,
            criteria.living_area.min,
            criteria.living_area.max,
            "Surface",
            "Surface habitable inconnue",
        )
        ev.minimum(p.rooms, criteria.rooms_min, "Nombre de pièces")
        ev.minimum(p.bedrooms, criteria.bedrooms_min, "Nombre de chambres")
        _energy(ev, criteria, p)
        features = p.attributes.get("features", {})
        for feature in criteria.features_required:
            present = features.get(feature.value)
            label = FEATURE_LABELS.get(feature.value, feature.value)
            if present is None:
                ev.unknown(f"{label} non mentionné(e)")
            elif not present:
                ev.fail(f"Sans {label.lower()}")
        if criteria.heating:
            modes = p.attributes.get("heating") or []
            wanted = {h.value for h in criteria.heating}
            if not modes:
                ev.unknown("Chauffage inconnu")
            elif not wanted & set(modes):
                ev.fail("Mode de chauffage")
    _land(ev, criteria, p, is_land)

    text = fold(p.text)
    for word in criteria.keywords.exclude:
        if fold(word) in text:
            ev.fail(f"Mot exclu : {word}")
    for word in criteria.keywords.include:
        if fold(word) not in text:
            ev.unknown(f"« {word} » non mentionné")
    if criteria.risks.exclude_flood_zones or criteria.risks.exclude_clay_shrink_high:
        ev.unknown("Risques à vérifier")

    if ev.reason:
        return MatchResult(False, reason=ev.reason)
    return MatchResult(True, to_check=ev.to_check)
