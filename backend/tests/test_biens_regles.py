"""Règles du lot 2a sans base de données : caractéristiques, dédoublonnage, matching, géocodage."""

import json
from typing import Any

import httpx
import pytest

from recherches_immo.domain.enums import PropertyType
from recherches_immo.pipeline import dedup, features
from recherches_immo.pipeline.matching import PropertyFacts, distance_km, evaluate
from recherches_immo.schemas.criteria import SearchCriteria
from recherches_immo.services.geocoding import (
    CommuneGeocoder,
    GeocodingUnavailable,
    normalize_name,
)
from recherches_immo.services.photos import dhash, hamming

# --- Caractéristiques -----------------------------------------------------------------------


def test_detect_features() -> None:
    found = features.detect(
        "Maison de plain-pied avec garage double, chauffage au gaz et poêle à bois. "
        "Tout à l'égout. Construite en 1998. Travaux à prévoir."
    )
    assert found["features"] == {
        "garage": True,
        "plain_pied": True,
        "assainissement_collectif": True,
    }
    assert found["heating"] == ["gaz", "bois"]
    assert found["year_built"] == 1998
    assert found["works"] is True
    assert "buildable" not in found


def test_detect_absence_and_land() -> None:
    assert features.detect("Maison sans garage")["features"] == {"garage": False}
    terrain = features.detect("Terrain à bâtir viabilisé de 600 m²")
    assert (terrain["buildable"], terrain["serviced"]) == (True, True)
    assert features.detect("Terrain non constructible, à viabiliser") == {
        "buildable": False,
        "serviced": False,
    }
    merged = features.merge({"features": {"garage": False}}, {"features": {"garage": True}})
    assert merged["features"]["garage"] is True


# --- Dédoublonnage --------------------------------------------------------------------------


def cand(**kw: Any) -> dedup.Candidate:
    base: dict[str, Any] = {
        "price": 233200,
        "living_area": 108.0,
        "land_area": 746.0,
        "rooms": 5,
        "bedrooms": 4,
        "photo_hash": None,
        "text": "Maison à vendre à Segré en Anjou Bleu, 4 chambres de plain-pied",
    }
    base.update(kw)
    return dedup.Candidate(**base)


def test_same_house_on_two_sites() -> None:
    agence = cand()
    portail = cand(price=233000, rooms=None, text="Maison plain-pied 4 chambres Segré")
    assert dedup.score(agence, portail) >= dedup.SAME_PROPERTY_SCORE
    assert dedup.same_property(agence, portail)


def test_builder_offers_stay_distinct() -> None:
    # Offres « Terrain+Maison » réelles : même terrain, prix proches, surfaces différentes.
    a = cand(price=193480, living_area=74.0, land_area=833.0, rooms=3, bedrooms=2, text="")
    b = cand(price=194423, living_area=62.0, land_area=833.0, rooms=3, bedrooms=2, text="")
    assert not dedup.same_property(a, b)


def test_price_gap_and_same_source() -> None:
    assert not dedup.same_property(cand(), cand(price=300000))
    # Même source, identifiants différents : seulement si la photo est la même (republication).
    assert not dedup.same_property(cand(), cand(), same_source=True)
    photo = "f0e1d2c3b4a59687"
    near = f"{int(photo, 16) ^ 0b111:016x}"  # 3 bits d'écart
    assert dedup.same_property(cand(photo_hash=photo), cand(photo_hash=near), same_source=True)


def test_dhash_is_stable() -> None:
    from io import BytesIO

    from PIL import Image

    img = Image.linear_gradient("L").resize((300, 200))
    buf_png, buf_jpg = BytesIO(), BytesIO()
    img.save(buf_png, "PNG")
    img.save(buf_jpg, "JPEG", quality=60)
    a, b = dhash(buf_png.getvalue()), dhash(buf_jpg.getvalue())
    assert a and b and hamming(a, b) <= 6
    assert dhash(b"pas une image") is None


# --- Matching -------------------------------------------------------------------------------

ANGERS = {"lat": 47.4784, "lon": -0.5632}


def criteria(**kw: Any) -> SearchCriteria:
    data: dict[str, Any] = {
        "zone": {"kind": "radius", "label": "Angers", **ANGERS, "radius_km": 20},
        "price": {"min": None, "max": 350000},
    }
    data.update(kw)
    return SearchCriteria.model_validate(data)


def house(**kw: Any) -> PropertyFacts:
    base: dict[str, Any] = {
        "property_type": PropertyType.MAISON,
        "price": 320250,
        "living_area": 88.0,
        "land_area": 272.0,
        "bedrooms": 3,
        "insee_code": "49278",
        "postal_code": "49130",
        "lat": 47.43,
        "lon": -0.57,
        "text": "Maison récente à vendre Sainte-Gemmes-sur-Loire",
    }
    base.update(kw)
    return PropertyFacts(**base)


def test_radius_and_price() -> None:
    assert distance_km(47.4784, -0.5632, 47.43, -0.57) == pytest.approx(5.4, abs=0.3)
    ok = evaluate(criteria(), house())
    assert ok.matched and ok.to_check == []
    assert not evaluate(criteria(), house(price=400000)).matched
    far = evaluate(criteria(), house(lat=47.27, lon=-0.44))  # Terranjou, ~25 km
    assert not far.matched and far.reason == "Hors du rayon"


def test_unknown_values_are_kept_to_check() -> None:
    c = criteria(
        energy={"dpe_max": "D"},
        bedrooms_min=3,
        features_required=["garage"],
        keywords={"include": ["jardin"], "exclude": ["viager"]},
    )
    result = evaluate(c, house(bedrooms=None, lat=None, lon=None))
    assert result.matched
    assert result.to_check == [
        "Localisation inconnue",
        "Nombre de chambres inconnu",
        "DPE inconnu",
        "Garage non mentionné(e)",
        "« jardin » non mentionné",
    ]
    assert not evaluate(c, house(dpe="F")).matched
    assert not evaluate(c, house(text="Vente en viager occupé")).matched
    strict = criteria(energy={"dpe_max": "D", "include_unknown": False})
    assert not evaluate(strict, house()).matched


def test_terrain_rules() -> None:
    c = criteria(property_types=["terrain"], land={"area": {"min": 500}, "buildable": True})
    terrain = house(
        property_type=PropertyType.TERRAIN, price=96900, living_area=None, land_area=716.0
    )
    result = evaluate(c, terrain)
    assert result.matched and result.to_check == ["Constructible ?"]
    built = PropertyFacts(**{**terrain.__dict__, "attributes": {"buildable": True}})
    assert evaluate(c, built).to_check == []
    assert not evaluate(c, house()).matched  # une maison n'est pas un terrain


def test_communes_and_departements() -> None:
    communes = criteria(zone={"kind": "communes", "insee_codes": ["49278"]})
    assert evaluate(communes, house()).matched
    assert not evaluate(communes, house(insee_code="49007", postal_code="49000")).matched
    dept = criteria(zone={"kind": "departements", "codes": ["49"]})
    assert evaluate(dept, house()).matched
    assert not evaluate(dept, house(insee_code="72065", postal_code="72650")).matched


# --- Géocodage ------------------------------------------------------------------------------

COMMUNES = {
    "49130": [
        {
            "nom": "Sainte-Gemmes-sur-Loire",
            "code": "49278",
            "codesPostaux": ["49130"],
            "codeDepartement": "49",
            "centre": {"type": "Point", "coordinates": [-0.57, 47.43]},
        },
        {
            "nom": "Les Ponts-de-Cé",
            "code": "49246",
            "codesPostaux": ["49130"],
            "codeDepartement": "49",
            "centre": {"type": "Point", "coordinates": [-0.52, 47.42]},
        },
    ],
}
TERRANJOU = {
    "nom": "Terranjou",
    "code": "49086",
    "codesPostaux": ["49380", "49540"],
    "codeDepartement": "49",
    "centre": {"type": "Point", "coordinates": [-0.443, 47.269]},
}


def fake_apis(request: httpx.Request) -> httpx.Response:
    params = dict(request.url.params)
    if request.url.host == "geo.api.gouv.fr":
        if request.url.path == "/communes/49086":
            return httpx.Response(200, json=TERRANJOU)
        if "codePostal" in params:
            return httpx.Response(200, json=COMMUNES.get(params["codePostal"], []))
        if normalize_name(params.get("nom")) == "sainte gemmes sur loire":
            return httpx.Response(200, json=COMMUNES["49130"][:1])
        return httpx.Response(200, json=[])
    if request.url.host == "data.geopf.fr":
        feature = {
            "properties": {"citycode": "49086", "city": "Terranjou", "oldcity": "Martigné-Briand"}
        }
        if normalize_name(params.get("q")) == "martigne briand":
            return httpx.Response(200, json={"features": [feature]})
        return httpx.Response(200, json={"features": []})
    return httpx.Response(404)


def geocoder(handler: Any = fake_apis) -> CommuneGeocoder:
    return CommuneGeocoder(httpx.Client(transport=httpx.MockTransport(handler)), "49")


def test_geocoder_cases() -> None:
    g = geocoder()
    place = g.locate("Sainte-Gemmes-sur-Loire", "49130")
    assert place and (place.insee_code, place.postal_code) == ("49278", "49130")
    # Code postal partagé, nom inconnu : on ne devine pas.
    assert g.locate(None, "49130") is None
    assert g.locate("SAINTE GEMMES SUR LOIRE", None).insee_code == "49278"  # type: ignore[union-attr]
    old = g.locate("MARTIGNE BRIAND", None)
    assert old and old.name == "Terranjou"


def test_geocoder_unavailable() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, content=json.dumps({}).encode())

    with pytest.raises(GeocodingUnavailable):
        geocoder(down).locate("Angers", None)
