import pytest

from recherches_immo.domain.enums import PropertyType
from recherches_immo.pipeline import normalize as nz


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("289 000 €", 289000),
        ("289 000 €", 289000),
        ("Prix : 1.250.000 euros", 1250000),
        ("165000 € - 95 m²", 165000),
        ("Frais d'agence 5 % - 350 € de charges - 210 000 €", 210000),
        ("Pas de prix", None),
    ],
)
def test_parse_price(text: str, expected: int | None) -> None:
    assert nz.parse_price(text) == expected


def test_parse_areas_living_and_land() -> None:
    areas = nz.parse_areas("Maison · 5 pièces · 120 m² · terrain 650 m²")
    assert areas.living == 120
    assert areas.land == 650


def test_parse_areas_second_larger_value_is_land() -> None:
    areas = nz.parse_areas("135 m² - 900 m²")
    assert (areas.living, areas.land) == (135, 900)


def test_parse_areas_for_terrain() -> None:
    assert nz.parse_areas("812 m²", PropertyType.TERRAIN).land == 812
    assert nz.parse_areas("812 m²", PropertyType.TERRAIN).living is None


def test_parse_areas_decimal() -> None:
    assert nz.parse_areas("Surface 98,5 m2").living == 98.5


@pytest.mark.parametrize(
    ("text", "rooms", "bedrooms"),
    [
        ("Maison 5 pièces, 3 chambres", 5, 3),
        ("T4 avec 2 ch.", 4, 2),
        ("6 p 4 ch 142 m²", 6, 4),
        ("Terrain nu", None, None),
    ],
)
def test_rooms(text: str, rooms: int | None, bedrooms: int | None) -> None:
    assert nz.parse_rooms(text) == rooms
    assert nz.parse_bedrooms(text) == bedrooms


@pytest.mark.parametrize(
    ("text", "city", "cp"),
    [
        ("Angers (49000)", "Angers", "49000"),
        ("Avrillé 49240", "Avrillé", "49240"),
        ("Maison 120 m² Avrillé 49240", None, None),  # ambigu hors ligne isolée
        ("DPE : F Brissac Loire Aubance (49320)", "Brissac Loire Aubance", "49320"),
        ("Saint-Léger-de-Linnières 49070", "Saint-Léger-de-Linnières", "49070"),
        ("Les Ponts-de-Cé (49130)", "Les Ponts-de-Cé", "49130"),
        ("49240 Avrillé", "Avrillé", "49240"),
        ("Brissac Loire Aubance (49320)", "Brissac Loire Aubance", "49320"),
        ("Prix 35000 € à voir", None, None),
    ],
)
def test_parse_location(text: str, city: str | None, cp: str | None) -> None:
    assert nz.parse_location(text) == (city, cp)


def test_energy() -> None:
    assert nz.parse_energy("DPE : F, GES E") == ("F", "E")
    assert nz.parse_energy("Classe énergie C") == ("C", None)


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (("Longère à rénover",), PropertyType.MAISON),
        (("Terrain constructible viabilisé",), PropertyType.TERRAIN),
        (("Maison avec grand terrain",), PropertyType.MAISON),
        ((None, "https://x.fr/vente/terrain-beaucouze/ref-1"), PropertyType.TERRAIN),
        (("Appartement T3",), PropertyType.APPARTEMENT),
        (("Local commercial",), PropertyType.AUTRE),
    ],
)
def test_infer_property_type(texts: tuple[str | None, ...], expected: PropertyType) -> None:
    assert nz.infer_property_type(*texts) == expected


def test_location_on_two_lines() -> None:
    from recherches_immo.pipeline.normalize import parse_location_lines

    assert parse_location_lines(["98 m²", "Val d'Erdre-Auxence", "(49370)", "Voir"]) == (
        "Val d'Erdre-Auxence",
        "49370",
    )
