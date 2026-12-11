"""Extraction d'informations à partir de texte libre d'annonce (français).

Fonctions pures, partagées par les parsers d'e-mails et les scrapers.
"""

import re
import unicodedata
from dataclasses import dataclass

from recherches_immo.domain.enums import PropertyType

_SPACES = "   "
_NUM_SEP = rf"[ .{_SPACES}]"

_PRICE_RE = re.compile(
    rf"(?<![\d,])(\d{{1,3}}(?:{_NUM_SEP}\d{{3}})+|\d{{4,9}})\s*(?:€|euros?\b|eur\b)",
    re.IGNORECASE,
)
_AREA_RE = re.compile(r"(\d{1,3}(?:[   ]\d{3})*(?:[.,]\d+)?)\s*m(?:²|2)(?![\w])", re.I)
_ROOMS_RE = re.compile(r"(\d{1,2})\s*p(?:i[eè]ces?\b|\.|\b)", re.I)
_TYPE_ROOMS_RE = re.compile(r"\b[TF](\d{1,2})\b")
_BEDROOMS_RE = re.compile(r"(\d{1,2})\s*(?:chambres?\b|ch\b\.?)", re.I)
_CITY_WORD = r"[A-ZÀ-Ýa-zß-ÿ][A-Za-zÀ-ÿ'’]+"
_CITY = (
    rf"[A-ZÀ-Ý][A-Za-zÀ-ÿ'’]+(?:(?:[ \-]|-sur-|-en-)(?:{_CITY_WORD}|[ld]['’]{_CITY_WORD})){{0,5}}"
)
_CITY_CP_RE = re.compile(rf"({_CITY})\s*\((\d{{5}})\)")
_CP_CITY_RE = re.compile(rf"(?<!\d)(\d{{5}})(?!\s*(?:€|euros?|\d))\s+({_CITY})")
_CITY_CP_LINE_RE = re.compile(rf"^\s*({_CITY})\s+(\d{{5}})\s*$")
_DPE_RE = re.compile(r"\b(?:DPE|classe [ée]nergie|[ée]nergie)\s*:?\s*([A-G])\b", re.I)
_GES_RE = re.compile(r"\b(?:GES|[ée]missions?)\s*:?\s*([A-G])\b", re.I)

_LAND_HINTS = ("terrain", "parcelle", "jardin de", "sur un terrain", "sur terrain")

_TYPE_KEYWORDS: list[tuple[PropertyType, tuple[str, ...]]] = [
    (
        PropertyType.MAISON,
        (
            "maison",
            "villa",
            "longere",
            "longère",
            "pavillon",
            "fermette",
            "chaumiere",
            "propriete",
            "propriété",
            "corps de ferme",
            "demeure",
        ),
    ),
    (PropertyType.APPARTEMENT, ("appartement", "studio", "duplex", "loft")),
    (PropertyType.IMMEUBLE, ("immeuble",)),
    (PropertyType.TERRAIN, ("terrain", "parcelle")),
]


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    for ch in _SPACES:
        text = text.replace(ch, " ")
    return re.sub(r"\s+", " ", text).strip()


def _to_number(raw: str) -> float:
    raw = re.sub(r"[ .   ]", "", raw) if re.search(r"\d[ .]\d{3}\b", raw) else raw
    return float(raw.replace(" ", "").replace(",", "."))


def parse_price(text: str | None) -> int | None:
    """Premier montant en euros plausible pour une vente (≥ 1 000 €)."""
    for match in _PRICE_RE.finditer(clean_text(text)):
        value = int(re.sub(r"\D", "", match.group(1)))
        if value >= 1000:
            return value
    return None


@dataclass(frozen=True)
class Areas:
    living: float | None = None
    land: float | None = None


def parse_areas(text: str | None, property_type: PropertyType | None = None) -> Areas:
    """Surfaces habitable et terrain. Un nombre de m² précédé de « terrain » est un terrain."""
    text = clean_text(text)
    living: float | None = None
    land: float | None = None
    for match in _AREA_RE.finditer(text):
        value = _to_number(match.group(1))
        context_before = text[max(0, match.start() - 25) : match.start()].lower()
        context_after = text[match.end() : match.end() + 15].lower()
        is_land = any(h in context_before for h in _LAND_HINTS) or "de terrain" in context_after
        if is_land or (property_type == PropertyType.TERRAIN and living is None and land is None):
            land = land or value
        elif living is None:
            living = value
        elif land is None and value > living:
            # « 120 m² - 800 m² » : la seconde valeur, plus grande, est généralement le terrain.
            land = value
    if property_type == PropertyType.TERRAIN and land is None and living is not None:
        land, living = living, None
    return Areas(living=living, land=land)


def parse_rooms(text: str | None) -> int | None:
    text = clean_text(text)
    if m := _ROOMS_RE.search(text):
        return int(m.group(1))
    if m := _TYPE_ROOMS_RE.search(text):
        return int(m.group(1))
    return None


def parse_bedrooms(text: str | None) -> int | None:
    if m := _BEDROOMS_RE.search(clean_text(text)):
        return int(m.group(1))
    return None


def parse_location(text: str | None) -> tuple[str | None, str | None]:
    """Retourne (ville, code postal) depuis « Angers (49000) », « 49000 Angers » ou une ligne
    « Angers 49000 ». Pour un bloc de plusieurs lignes, utiliser `parse_location_lines`."""
    text = clean_text(text)
    if m := _CITY_CP_RE.search(text):
        return m.group(1).strip(" -,"), m.group(2)
    if m := _CP_CITY_RE.search(text):
        return m.group(2).strip(" -,"), m.group(1)
    if m := _CITY_CP_LINE_RE.match(text):
        return m.group(1).strip(" -,"), m.group(2)
    return None, None


def parse_location_lines(lines: list[str]) -> tuple[str | None, str | None]:
    """Cherche la localisation ligne par ligne (évite de coller la ville au texte voisin).
    Gère aussi la ville et le code postal sur deux lignes : « Angers » puis « (49000) »."""
    for i, line in enumerate(lines):
        city, cp = parse_location(line)
        if cp:
            return city, cp
        if i + 1 < len(lines) and re.fullmatch(r"\(?\d{5}\)?", lines[i + 1].strip()):
            city, cp = parse_location(f"{line} ({lines[i + 1].strip(' ()')})")
            if cp:
                return city, cp
    return parse_location(" ".join(lines))


def parse_energy(text: str | None) -> tuple[str | None, str | None]:
    text = clean_text(text)
    dpe = m.group(1).upper() if (m := _DPE_RE.search(text)) else None
    ges = m.group(1).upper() if (m := _GES_RE.search(text)) else None
    return dpe, ges


def infer_property_type(*texts: str | None) -> PropertyType:
    """Type de bien d'après le titre, l'URL, la description (dans cet ordre de priorité)."""
    for text in texts:
        lowered = clean_text(text).lower()
        if not lowered:
            continue
        for ptype, words in _TYPE_KEYWORDS:
            if any(re.search(rf"\b{re.escape(w)}", lowered) for w in words):
                return ptype
    return PropertyType.AUTRE
