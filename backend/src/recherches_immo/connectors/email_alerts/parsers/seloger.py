import re

from recherches_immo.connectors.base import RawListing
from recherches_immo.connectors.email_alerts.parsers.base import AlertParser
from recherches_immo.domain.enums import PropertyType
from recherches_immo.pipeline import normalize as nz

# « 3 976 €/m² » : prix au mètre carré affiché sous le prix.
_PRICE_PER_M2_RE = re.compile(r"(\d{1,3}(?: \d{3})*|\d+)\s*€\s*/\s*m(?:²|2)", re.I)
# Surfaces seules (« 134 m² »), sans le « €/m² » du prix au mètre carré.
_AREA_RE = re.compile(r"(?<![/\d])(\d{1,3}(?: \d{3})*(?:[.,]\d+)?)\s*m(?:²|2)(?!\w)", re.I)
_HOUSE_AND_LAND_RE = re.compile(r"^\s*terrain\s*\+\s*maison", re.I)


def _area(raw: str) -> float:
    return float(raw.replace(" ", "").replace(",", "."))


class SelogerParser(AlertParser):
    key = "seloger"
    label = "SeLoger"
    # Format actuel (identifiant alphanumérique) :
    # https://www.seloger.com/annonce/achat/pays-de-la-loire/maine-et-loire-49/angers-49000/2698DYIDB4E8
    # Ancien format : https://www.seloger.com/annonces/achat/maison/angers-49/lac-de-maine/212345678.htm
    # Offres « Terrain+Maison » des constructeurs : https://www.seloger-construire.com/detail/286326005
    listing_url_re = re.compile(
        r"(?:seloger\.com/annonces?/achat/[^\s\"'<>?#]*/|seloger-construire\.com/detail/)"
        r"([A-Za-z0-9]{6,})(?:\.htm)?(?=[/?#\"'<>\s]|$)"
    )
    # Les e-mails actuels ne contiennent que des liens de suivi opaques.
    tracking_hosts = ("click.by.seloger.com",)
    listing_link_text_re = re.compile(r"\bvoir\s+l.annonce\b", re.I)

    def enrich(self, listing: RawListing, block_text: str) -> RawListing:
        text = nz.clean_text(block_text)
        if listing.title and _HOUSE_AND_LAND_RE.match(listing.title):
            # Offre de constructeur « terrain + maison » : c'est une maison à construire.
            listing.property_type = PropertyType.MAISON
            listing.extra["offre"] = "terrain_maison"
        m = _PRICE_PER_M2_RE.search(text)
        if not m or not listing.price or listing.property_type == PropertyType.TERRAIN:
            return listing
        price_per_m2 = int(m.group(1).replace(" ", ""))
        if price_per_m2 <= 0:
            return listing
        # La surface habitable se déduit du prix et du prix au m² ; les autres surfaces de la
        # carte sont celles du terrain.
        estimate = listing.price / price_per_m2
        areas = [_area(a.group(1)) for a in _AREA_RE.finditer(text)]
        living = next((a for a in areas if abs(a - estimate) <= max(2.0, estimate * 0.05)), None)
        others = [a for a in areas if a != living]
        listing.living_area = living if living is not None else float(round(estimate))
        listing.land_area = max(others) if others else None
        return listing
