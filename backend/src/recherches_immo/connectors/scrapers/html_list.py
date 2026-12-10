"""Scraper générique de pages de résultats, entièrement configurable par sélecteurs CSS.

Permet d'ajouter une agence locale depuis l'interface, sans écrire de code : on indique l'URL de
la page de résultats (déjà filtrée sur le site : vente, maison/terrain, Maine-et-Loire…) et les
sélecteurs CSS des cartes d'annonces.
"""

import re
from urllib.parse import urljoin

from pydantic import BaseModel, Field, HttpUrl, field_validator
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from recherches_immo.connectors.base import (
    CollectContext,
    CollectResult,
    Connector,
    ConnectorError,
    RawListing,
)
from recherches_immo.connectors.registry import register
from recherches_immo.connectors.scrapers.http import PoliteHttpClient
from recherches_immo.domain.enums import PropertyType, SourceKind
from recherches_immo.pipeline import normalize as nz

FIELD_NAMES = ("title", "price", "surface", "location", "description", "image")


class HtmlListConfig(BaseModel):
    start_urls: list[HttpUrl] = Field(min_length=1, description="Pages de résultats à parcourir")
    item_selector: str = Field(description="Sélecteur CSS d'une carte d'annonce")
    link_selector: str = Field(default="a[href]", description="Lien vers l'annonce, dans la carte")
    fields: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Sélecteurs par champ (title, price, surface, location, description, image). "
            "Suffixe « @attr » pour lire un attribut, ex. « img@src »."
        ),
    )
    external_id_regex: str = Field(
        default=r"(\d{4,})(?:\D*)$",
        description="Regex appliquée à l'URL de l'annonce ; groupe 1 = identifiant",
    )
    next_page_selector: str | None = Field(default=None, description="Lien « page suivante »")
    max_pages: int = Field(default=3, ge=1, le=20)
    min_delay_s: float = Field(default=5.0, ge=1.0, le=120.0)
    property_type: PropertyType | None = Field(
        default=None, description="Type imposé si la page ne liste qu'un type de bien"
    )

    @field_validator("fields")
    @classmethod
    def _known_fields(cls, v: dict[str, str]) -> dict[str, str]:
        unknown = set(v) - set(FIELD_NAMES)
        if unknown:
            raise ValueError(f"Champs inconnus : {', '.join(sorted(unknown))}")
        return v

    @field_validator("external_id_regex")
    @classmethod
    def _regex(cls, v: str) -> str:
        try:
            if re.compile(v).groups < 1:
                raise ValueError("La regex doit contenir un groupe capturant.")
        except re.error as exc:
            raise ValueError(f"Regex invalide : {exc}") from exc
        return v


def _select(node: Node, spec: str | None) -> str | None:
    if not spec:
        return None
    selector, _, attr = spec.partition("@")
    found = node.css_first(selector) if selector else node
    if found is None:
        return None
    value = found.attributes.get(attr) if attr else found.text(separator=" ")
    return nz.clean_text(value) or None


def parse_listing_page(
    html: str, page_url: str, config: HtmlListConfig
) -> tuple[list[RawListing], str | None]:
    tree = HTMLParser(html)
    id_re = re.compile(config.external_id_regex)
    listings: list[RawListing] = []
    for card in tree.css(config.item_selector):
        link = card if card.tag == "a" else card.css_first(config.link_selector)
        href = link.attributes.get("href") if link is not None else None
        if not href:
            continue
        url = urljoin(page_url, href)
        m = id_re.search(url)
        if not m:
            continue
        f = config.fields
        card_text = nz.clean_text(card.text(separator=" "))
        title = _select(card, f.get("title")) or (nz.clean_text(link.text()) if link else None)
        ptype = config.property_type or nz.infer_property_type(title, url, card_text)
        surface_text = _select(card, f.get("surface")) or card_text
        areas = nz.parse_areas(surface_text, ptype)
        location_text = _select(card, f.get("location")) or card_text
        city, cp = nz.parse_location(location_text)
        image = _select(card, f.get("image"))
        dpe, ges = nz.parse_energy(card_text)
        listings.append(
            RawListing(
                external_id=m.group(1),
                url=url,
                title=title,
                description=_select(card, f.get("description")) or card_text[:2000],
                property_type=ptype,
                price=nz.parse_price(_select(card, f.get("price")) or card_text),
                living_area=areas.living,
                land_area=areas.land,
                rooms=nz.parse_rooms(card_text) if ptype != PropertyType.TERRAIN else None,
                bedrooms=nz.parse_bedrooms(card_text),
                city=city if city else (location_text if f.get("location") else None),
                postal_code=cp,
                dpe=dpe,
                ges=ges,
                photos=[urljoin(page_url, image)] if image else [],
                extra={"page": page_url},
            )
        )
    next_url = None
    if config.next_page_selector:
        nxt = tree.css_first(config.next_page_selector)
        if nxt is not None and nxt.attributes.get("href"):
            next_url = urljoin(page_url, nxt.attributes["href"] or "")
    return listings, next_url


@register
class HtmlListConnector(Connector):
    key = "html_list"
    kind = SourceKind.SCRAPER
    label = "Page de résultats HTML (sélecteurs CSS)"
    description = (
        "Parcourt une ou plusieurs pages de résultats d'un site d'agence ou de lotisseur. "
        "Respecte robots.txt et espace les requêtes."
    )
    config_model = HtmlListConfig
    config: HtmlListConfig

    # Injectable pour les tests.
    client: PoliteHttpClient | None = None

    def collect(self, ctx: CollectContext) -> CollectResult:
        client = self.client or PoliteHttpClient(
            user_agent=ctx.settings.http_user_agent,
            timeout=ctx.settings.http_timeout_s,
            min_delay_s=self.config.min_delay_s,
        )
        result = CollectResult()
        seen: dict[str, RawListing] = {}
        max_pages = 1 if ctx.dry_run else self.config.max_pages
        try:
            for start in self.config.start_urls:
                url: str | None = str(start)
                pages = 0
                while url and pages < max_pages:
                    current = url
                    html = client.get_text(current)
                    listings, url = parse_listing_page(html, current, self.config)
                    pages += 1
                    if not listings and pages == 1:
                        result.warnings.append(
                            f"Aucune annonce reconnue sur {start} : vérifier les sélecteurs."
                        )
                    for listing in listings:
                        seen.setdefault(listing.external_id, listing)
        finally:
            if self.client is None:
                client.close()
        if not seen and result.warnings:
            raise ConnectorError(" ".join(result.warnings))
        result.listings = list(seen.values())
        return result
