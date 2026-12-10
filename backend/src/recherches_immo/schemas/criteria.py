"""Critères d'une recherche.

Schéma unique, partagé par l'API, le front (via OpenAPI) et le matching.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from recherches_immo.domain.enums import PropertyType

EnergyClass = Literal["A", "B", "C", "D", "E", "F", "G"]


class Feature(StrEnum):
    GARAGE = "garage"
    PISCINE = "piscine"
    PLAIN_PIED = "plain_pied"
    SOUS_SOL = "sous_sol"
    ASSAINISSEMENT_COLLECTIF = "assainissement_collectif"
    JARDIN = "jardin"


class Heating(StrEnum):
    GAZ = "gaz"
    ELECTRIQUE = "electrique"
    POMPE_A_CHALEUR = "pompe_a_chaleur"
    FIOUL = "fioul"
    BOIS = "bois"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ZoneCommunes(_Model):
    kind: Literal["communes"] = "communes"
    insee_codes: list[Annotated[str, Field(pattern=r"^(\d{5}|2[AB]\d{3})$")]] = []
    postal_codes: list[Annotated[str, Field(pattern=r"^\d{5}$")]] = []
    labels: dict[str, str] = Field(default={}, description="Nom affiché par code INSEE")

    @model_validator(mode="after")
    def _not_empty(self) -> "ZoneCommunes":
        if not self.insee_codes and not self.postal_codes:
            raise ValueError("Indiquez au moins une commune ou un code postal.")
        return self


class ZoneRadius(_Model):
    kind: Literal["radius"] = "radius"
    label: str = Field(max_length=120, description="Ville ou adresse de référence")
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    radius_km: float = Field(gt=0, le=200)


class ZoneDepartements(_Model):
    kind: Literal["departements"] = "departements"
    codes: list[Annotated[str, Field(pattern=r"^(\d{2,3}|2[AB])$")]] = Field(min_length=1)


Zone = Annotated[ZoneCommunes | ZoneRadius | ZoneDepartements, Field(discriminator="kind")]


class Range(_Model):
    min: float | None = Field(default=None, ge=0)
    max: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> "Range":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Le minimum doit être inférieur ou égal au maximum.")
        return self


class LandCriteria(_Model):
    area: Range = Range()
    buildable: bool | None = Field(default=None, description="Exiger un terrain constructible")
    serviced: bool | None = Field(default=None, description="Exiger un terrain viabilisé")
    plu_zones: list[str] = Field(default=[], description="Zones PLU acceptées (ex. U, AU)")


class EnergyCriteria(_Model):
    dpe_max: EnergyClass | None = None
    ges_max: EnergyClass | None = None
    include_unknown: bool = Field(default=True, description="Garder les annonces sans DPE connu")
    exclude_works: bool = Field(default=False, description="Exclure les biens à rénover")
    year_built_min: int | None = Field(default=None, ge=1500, le=2100)


class KeywordCriteria(_Model):
    include: list[str] = []
    exclude: list[str] = Field(default=["viager"])

    @field_validator("include", "exclude")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        return sorted({w.strip().lower() for w in v if w.strip()})


class RiskCriteria(_Model):
    exclude_flood_zones: bool = False
    exclude_clay_shrink_high: bool = False


class SearchCriteria(_Model):
    property_types: list[PropertyType] = Field(
        default=[PropertyType.MAISON, PropertyType.TERRAIN], min_length=1
    )
    zone: Zone
    price: Range = Range()
    living_area: Range = Range()
    rooms_min: int | None = Field(default=None, ge=0)
    bedrooms_min: int | None = Field(default=None, ge=0)
    land: LandCriteria = LandCriteria()
    energy: EnergyCriteria = EnergyCriteria()
    features_required: list[Feature] = []
    heating: list[Heating] = Field(
        default=[], description="Modes de chauffage acceptés (vide = tous)"
    )
    keywords: KeywordCriteria = KeywordCriteria()
    risks: RiskCriteria = RiskCriteria()


class NotifySettings(_Model):
    """Règles d'alerte d'une recherche (utilisées à partir du lot 2)."""

    channels: list[Literal["email", "telegram"]] = ["email", "telegram"]
    on_new: Literal["immediate", "digest", "off"] = "immediate"
    price_drop_min_pct: float = Field(default=3.0, ge=0, le=100)
