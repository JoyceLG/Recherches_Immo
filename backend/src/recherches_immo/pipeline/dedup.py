"""Dédoublonnage : deux annonces décrivent-elles le même bien ?

On ne compare que des annonces du même type et de la même commune. Chaque indice ajoute ou
retire des points ; au-delà de `SAME_PROPERTY_SCORE`, les annonces forment un seul bien.

| Indice | Points |
|---|---|
| Prix : écart ≤ 0,5 % / 3 % / 8 % / au-delà | +3 / +2 / +1 / −3 |
| Surface habitable : ≤ 1 m² ou 2 % / ≤ 6 % / au-delà | +3 / +1 / −3 |
| Terrain : ≤ 2 % / ≤ 8 % / au-delà | +2 / +1 / −2 |
| Chambres, pièces : identiques / différentes | +1 / −1 (−2 si l'écart dépasse 1) |
| Photo : distance ≤ 6 / ≤ 12 / > 24 | +6 / +2 / −2 |
| Texte : mots communs ≥ 50 % / ≥ 30 % | +2 / +1 |

Un écart de prix de plus de 15 % exclut le rapprochement, quels que soient les autres indices.

Exemple : même maison sur deux sites, prix identique (+3), 108 m² des deux côtés (+3) et
3 chambres (+1) : 7 points, au-dessus du seuil de 6. Deux maisons d'un même constructeur au
même prix mais de 62 et 74 m² perdent 3 points sur la surface et restent distinctes.
"""

import re
from dataclasses import dataclass

from recherches_immo.pipeline.features import fold

SAME_PROPERTY_SCORE = 6
# Au-delà de cet écart de prix, jamais le même bien (les frais d'agence ne l'expliquent pas).
MAX_PRICE_GAP = 0.15
# Annonces de la même source : il faut la même photo (annonce republiée).
SAME_SOURCE_MAX_PHOTO_DISTANCE = 6

_STOP_WORDS = {
    "avec", "dans", "pour", "vente", "vendre", "maison", "terrain", "pieces", "piece",
    "chambres", "chambre", "situee", "situe", "proche", "belle", "beau", "tres", "cette",
    "votre", "sans", "plus", "sous", "entre", "comprenant",
}  # fmt: skip


@dataclass(frozen=True)
class Candidate:
    """Ce que l'on compare d'une annonce."""

    price: int | None
    living_area: float | None
    land_area: float | None
    rooms: int | None
    bedrooms: int | None
    photo_hash: str | None
    text: str


def _rel(a: float, b: float) -> float:
    return abs(a - b) / max(abs(a), abs(b), 1.0)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", fold(text)) if w not in _STOP_WORDS}


def photo_distance(a: str | None, b: str | None) -> int | None:
    if not a or not b:
        return None
    return (int(a, 16) ^ int(b, 16)).bit_count()


def score(a: Candidate, b: Candidate) -> int:
    points = 0
    if a.price and b.price:
        r = _rel(a.price, b.price)
        points += 3 if r <= 0.005 else 2 if r <= 0.03 else 1 if r <= 0.08 else -3
    if a.living_area and b.living_area:
        diff = abs(a.living_area - b.living_area)
        r = _rel(a.living_area, b.living_area)
        points += 3 if diff <= 1 or r <= 0.02 else 1 if r <= 0.06 else -3
    if a.land_area and b.land_area:
        r = _rel(a.land_area, b.land_area)
        points += 2 if r <= 0.02 else 1 if r <= 0.08 else -2
    for x, y in ((a.bedrooms, b.bedrooms), (a.rooms, b.rooms)):
        if x is not None and y is not None:
            points += 1 if x == y else -1 if abs(x - y) == 1 else -2
    distance = photo_distance(a.photo_hash, b.photo_hash)
    if distance is not None:
        points += 6 if distance <= 6 else 2 if distance <= 12 else -2 if distance > 24 else 0
    wa, wb = _words(a.text), _words(b.text)
    if wa and wb:
        overlap = len(wa & wb) / min(len(wa), len(wb))
        points += 2 if overlap >= 0.5 else 1 if overlap >= 0.3 else 0
    return points


def same_property(a: Candidate, b: Candidate, same_source: bool = False) -> bool:
    if a.price and b.price and _rel(a.price, b.price) > MAX_PRICE_GAP:
        return False
    if same_source:
        distance = photo_distance(a.photo_hash, b.photo_hash)
        return distance is not None and distance <= SAME_SOURCE_MAX_PHOTO_DISTANCE
    return score(a, b) >= SAME_PROPERTY_SCORE
