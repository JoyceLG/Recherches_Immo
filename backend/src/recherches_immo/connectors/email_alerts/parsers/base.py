"""Extraction générique des annonces contenues dans un e-mail d'alerte.

Principe : chaque lien vers une annonce (reconnu par l'expression régulière du portail) est
rattaché à son « bloc » HTML (le plus grand ancêtre qui ne contient qu'une seule annonce).
Le texte du bloc est analysé par `pipeline.normalize`. Cette approche résiste bien aux
changements de mise en page, qui sont fréquents dans les e-mails des portails.

Certains portails (SeLoger) n'utilisent que des liens de suivi opaques, sans l'adresse de
l'annonce. Le parser repère alors chaque annonce par le texte de son lien (« Voir
l'annonce ») et demande l'adresse réelle au service de suivi (`resolve_link`).
"""

import hashlib
import re
from collections.abc import Callable
from typing import ClassVar
from urllib.parse import parse_qsl, unquote, urlsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from recherches_immo.connectors.base import ConnectorError, RawListing
from recherches_immo.domain.enums import PropertyType
from recherches_immo.pipeline import normalize as nz

_URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"')\]]+")
_CSS_URL_RE = re.compile(r"url\(\s*['\"]?(https?://[^'\")\s]+)")
_CP_ONLY_RE = re.compile(r"^\(?\d{5}\)?$")
_CP_END_RE = re.compile(r"\(\d{5}\)$")
# Un prix (et non un prix au m²) : « 340 000 € ».
_PRICE_IN_CARD_RE = re.compile(r"\d[\d ]{2,}\s*€(?!\s*/)")

# Résout un lien de suivi : retourne l'URL de destination, ou None si elle est inconnue.
LinkResolver = Callable[[str], str | None]


class LinkResolutionError(ConnectorError):
    """Le service de suivi n'a pas donné l'adresse de l'annonce (l'e-mail sera relu)."""


class AlertParser:
    key: ClassVar[str]
    label: ClassVar[str]
    # Expression dont le groupe 1 est l'identifiant de l'annonce sur le portail.
    listing_url_re: ClassVar[re.Pattern[str]]
    # Forme canonique de l'URL (sans traceurs), à partir de l'identifiant.
    canonical_url: ClassVar[str | None] = None
    # Liens de suivi opaques : hôtes du service de suivi, et texte du lien propre à chaque
    # annonce. Seuls ces liens-là sont résolus (jamais les liens de désinscription).
    tracking_hosts: ClassVar[tuple[str, ...]] = ()
    listing_link_text_re: ClassVar[re.Pattern[str] | None] = None

    def __init__(
        self,
        listing_url_re: re.Pattern[str] | None = None,
        resolve_link: LinkResolver | None = None,
    ) -> None:
        self.url_re: re.Pattern[str] = listing_url_re or type(self).listing_url_re
        self.resolve_link = resolve_link

    # --- Points d'extension -----------------------------------------------------------------

    def enrich(self, listing: RawListing, block_text: str) -> RawListing:
        """Ajustements spécifiques au portail (surcharge facultative)."""
        return listing

    # --- Algorithme générique ---------------------------------------------------------------

    def match_url(self, href: str) -> tuple[str, str] | None:
        """Retourne (identifiant, URL de l'annonce) si le lien mène à une annonce."""
        for candidate in _unwrap_tracking(href):
            if m := self.url_re.search(candidate):
                ext_id = m.group(1)
                url = (
                    self.canonical_url.format(id=ext_id)
                    if self.canonical_url
                    else candidate.split("?")[0]
                )
                return ext_id, url
        return None

    def parse(self, html: str, text: str = "") -> list[RawListing]:
        if html.strip():
            listings = self._parse_html(html)
            if listings:
                return listings
        return self._parse_text(text)

    def _parse_html(self, html: str) -> list[RawListing]:
        tree = HTMLParser(html)
        anchors: dict[str, list[tuple[Node, str]]] = {}
        for a in tree.css("a[href]"):
            href = a.attributes.get("href") or ""
            if found := self.match_url(href):
                anchors.setdefault(found[0], []).append((a, found[1]))
        if not anchors:
            return self._parse_tracked_html(tree)

        results: list[RawListing] = []
        for ext_id, links in anchors.items():
            block = _listing_block(links[0][0], ext_id, self)
            lines = [nz.clean_text(t) for t in block.text(separator="\n").split("\n")]
            lines = [t for t in lines if t]
            title = _best_title(links, block)
            results.append(
                self._build(ext_id, links[0][1], title, " ".join(lines), _photo(block), lines)
            )
        return results

    def _is_tracked_listing_link(self, a: Node) -> bool:
        pattern = self.listing_link_text_re
        if pattern is None or not pattern.search(nz.clean_text(a.text(separator=" "))):
            return False
        host = (urlsplit(a.attributes.get("href") or "").hostname or "").lower()
        return host in self.tracking_hosts

    def _parse_tracked_html(self, tree: HTMLParser) -> list[RawListing]:
        """Annonces dont tous les liens sont opaques : un bloc par lien « Voir l'annonce »."""
        links = [a for a in tree.css("a[href]") if self._is_tracked_listing_link(a)]
        if not links:
            return []
        if self.resolve_link is None:
            raise LinkResolutionError("Liens de suivi à résoudre, mais aucun résolveur fourni.")
        results: dict[str, RawListing] = {}
        for a in links:
            href = a.attributes.get("href") or ""
            target = self.resolve_link(href)
            if not target:
                # Pas de redirection : panne passagère ou lien expiré. L'e-mail sera relu.
                raise LinkResolutionError(
                    f"Adresse de l'annonce introuvable derrière le lien de suivi {href[:80]}…"
                )
            ext_id, url = self.match_url(target) or _fallback_id(target)
            if ext_id in results:
                continue
            block = _tracked_block(a, self)
            lines = [nz.clean_text(t) for t in block.text(separator="\n").split("\n")]
            lines = [t for t in lines if t]
            photo = _background_photo(block) or _photo(block)
            results[ext_id] = self._build(
                ext_id, url, _tracked_title(block, self), " ".join(lines), photo, lines
            )
        return list(results.values())

    def _parse_text(self, text: str) -> list[RawListing]:
        text = text or ""
        urls = list(_URL_IN_TEXT_RE.finditer(text))
        results: dict[str, RawListing] = {}
        for i, m in enumerate(urls):
            found = self.match_url(m.group(0))
            if not found or found[0] in results:
                continue
            prev_end = urls[i - 1].end() if i > 0 else 0
            # Le texte décrivant l'annonce précède généralement son lien.
            segment = nz.clean_text(text[prev_end : m.start()])
            title = segment.split(" - ")[0][:200] if segment else None
            results[found[0]] = self._build(found[0], found[1], title, segment, None)
        return list(results.values())

    def _build(
        self,
        ext_id: str,
        url: str,
        title: str | None,
        block_text: str,
        photo: str | None,
        lines: list[str] | None = None,
    ) -> RawListing:
        ptype = nz.infer_property_type(title, url, block_text)
        areas = nz.parse_areas(block_text, ptype)
        city, cp = nz.parse_location_lines(lines or [block_text])
        dpe, ges = nz.parse_energy(block_text)
        listing = RawListing(
            external_id=ext_id,
            url=url,
            title=title,
            description=block_text[:2000] or None,
            property_type=ptype,
            price=nz.parse_price(block_text),
            living_area=areas.living,
            land_area=areas.land,
            rooms=nz.parse_rooms(block_text) if ptype != PropertyType.TERRAIN else None,
            bedrooms=nz.parse_bedrooms(block_text),
            city=city,
            postal_code=cp,
            dpe=dpe,
            ges=ges,
            photos=[photo] if photo else [],
            extra={"parser": self.key},
        )
        return self.enrich(listing, block_text)


def _unwrap_tracking(href: str) -> list[str]:
    """Le lien lui-même, puis les URL cachées dans ses paramètres (liens de suivi des e-mails)."""
    candidates = [href, unquote(href)]
    try:
        for _, value in parse_qsl(urlsplit(href).query):
            if value.startswith("http"):
                candidates.append(value)
    except ValueError:
        pass
    return candidates


def _listing_ids_in(node: Node, parser: AlertParser) -> set[str]:
    ids: set[str] = set()
    for a in node.css("a[href]"):
        if found := parser.match_url(a.attributes.get("href") or ""):
            ids.add(found[0])
    return ids


def _listing_block(anchor: Node, ext_id: str, parser: AlertParser) -> Node:
    block = anchor
    node = anchor.parent
    while node is not None and node.tag not in ("body", "html"):
        ids = _listing_ids_in(node, parser)
        if ids - {ext_id}:
            break
        block = node
        node = node.parent
    return block


def _fallback_id(url: str) -> tuple[str, str]:
    """Destination d'un format inconnu (autre site du portail) : l'annonce est gardée, avec
    un identifiant stable tiré de son adresse sans paramètres de suivi."""
    clean = url.split("?")[0].split("#")[0].rstrip("/")
    return "url-" + hashlib.sha256(clean.encode()).hexdigest()[:16], clean


def _tracked_block(anchor: Node, parser: AlertParser) -> Node:
    """Carte de l'annonce : plus grand ancêtre du lien qui ne contient qu'un seul lien
    « Voir l'annonce »… sans déborder sur le reste de l'e-mail.

    Dans un e-mail à une seule annonce, la règle du lien unique remonterait jusqu'à l'e-mail
    entier (en-tête « Trop de mails ? », pied de page). On s'arrête donc aussi dès qu'un
    ancêtre devient nettement plus long que le premier bloc contenant le prix.
    """
    block = anchor
    card_len: int | None = None
    node = anchor.parent
    while node is not None and node.tag not in ("body", "html"):
        count = sum(1 for a in node.css("a[href]") if parser._is_tracked_listing_link(a))
        if count > 1:
            break
        length = len(nz.clean_text(node.text(separator=" ")))
        if card_len is None and _PRICE_IN_CARD_RE.search(nz.clean_text(node.text(separator=" "))):
            card_len = length
        if card_len is not None and length > max(2 * card_len, card_len + 300):
            break
        block = node
        node = node.parent
    return block


def _tracked_title(block: Node, parser: AlertParser) -> str | None:
    """Premier texte de lien qui n'est ni un prix, ni une ligne de caractéristiques
    (« 5 pièces · 134 m² »), ni une localisation (« Angers (49000) »)."""
    for a in block.css("a[href]"):
        text = nz.clean_text(a.text(separator=" "))
        if not text or parser._is_tracked_listing_link(a):
            continue
        if "€" in text or text[0].isdigit() or _CP_ONLY_RE.match(text) or _CP_END_RE.search(text):
            continue
        return text[:200]
    return None


def _background_photo(block: Node) -> str | None:
    """Photo affichée en image de fond CSS (fréquent dans les e-mails)."""
    for node in block.css("[style]"):
        if m := _CSS_URL_RE.search(node.attributes.get("style") or ""):
            return m.group(1)
    return None


def _best_title(links: list[tuple[Node, str]], block: Node) -> str | None:
    texts = [nz.clean_text(a.text(separator=" ")) for a, _ in links]
    texts = [t for t in texts if t and not t.lower().startswith(("voir", "http"))]
    # Un titre contient rarement le prix : préférer un texte sans « € ».
    texts.sort(key=lambda t: ("€" in t, -len(t)))
    if texts:
        return texts[0][:200]
    img = block.css_first("img[alt]")
    alt = nz.clean_text(img.attributes.get("alt")) if img is not None else ""
    return alt[:200] or None


def _photo(block: Node) -> str | None:
    for img in block.css("img[src]"):
        src = img.attributes.get("src") or ""
        width = img.attributes.get("width") or ""
        if not src.startswith("http") or width in ("1", "0"):
            continue
        if any(k in src.lower() for k in ("logo", "pixel", "tracking", "icon", "spacer")):
            continue
        return src
    return None
