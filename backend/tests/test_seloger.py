"""Alertes SeLoger réelles (décembre 2026) : liens de suivi opaques à résoudre.

La fixture est le HTML d'un vrai e-mail, anonymisé : les jetons de suivi sont remplacés par
`qs=TEST001`, `qs=TEST002`… et l'adresse du destinataire par une adresse factice.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from recherches_immo.connectors.base import CollectContext, ConnectorError
from recherches_immo.connectors.email_alerts.connector import EmailAlertConnector
from recherches_immo.connectors.email_alerts.imap_client import MailMessage, SkipFn
from recherches_immo.connectors.email_alerts.links import TrackingLinkResolver
from recherches_immo.connectors.email_alerts.parsers import PARSERS
from recherches_immo.connectors.email_alerts.parsers.base import LinkResolutionError
from recherches_immo.core.config import get_settings
from recherches_immo.domain.enums import PropertyType

LISTING_URL = (
    "https://www.seloger.com/annonce/achat/pays-de-la-loire/maine-et-loire-49/{slug}/{id}"
    "?utm_source=crm-b2c&utm_medium=email"
)
CONSTRUIRE_URL = "https://www.seloger-construire.com/detail/{id}?utm_source=crm-b2c"

# Destinations réelles des liens « Voir l'annonce » de l'e-mail (relevées le 11/12/2026) :
# les offres « Terrain+Maison » mènent au site seloger-construire.
REAL_TARGETS = [
    LISTING_URL.format(slug="sainte-gemmes-sur-loire-49130", id="2698DYIDB4E8"),
    CONSTRUIRE_URL.format(id="286326005"),
    CONSTRUIRE_URL.format(id="286326025"),
    CONSTRUIRE_URL.format(id="286326033"),
    LISTING_URL.format(slug="val-d-erdre-auxence-49370", id="2639TIHNZCZY"),
]


class FakeResolver:
    """Associe chaque lien de suivi à une destination, dans l'ordre de l'e-mail."""

    def __init__(self, targets: list[str | None] | None = None) -> None:
        self.calls: list[str] = []
        self.targets = REAL_TARGETS if targets is None else targets

    def __call__(self, url: str) -> str | None:
        self.calls.append(url)
        return self.targets[(len(self.calls) - 1) % len(self.targets)]


@pytest.fixture
def seloger_html(fixtures_dir: Path) -> str:
    return (fixtures_dir / "emails" / "seloger_alerte_2026.html").read_text(encoding="utf-8")


def test_url_formats() -> None:
    parser = PARSERS["seloger"]()
    current = LISTING_URL.format(slug="sainte-gemmes-sur-loire-49130", id="2698DYIDB4E8")
    assert parser.match_url(current) == (
        "2698DYIDB4E8",
        "https://www.seloger.com/annonce/achat/pays-de-la-loire/maine-et-loire-49/"
        "sainte-gemmes-sur-loire-49130/2698DYIDB4E8",
    )
    old = "https://www.seloger.com/annonces/achat/maison/angers-49/lac-de-maine/212345678.htm"
    assert parser.match_url(old) == ("212345678", old)
    assert parser.match_url(CONSTRUIRE_URL.format(id="286326005")) == (
        "286326005",
        "https://www.seloger-construire.com/detail/286326005",
    )
    assert parser.match_url("https://www.seloger.com/annonce/achat/") is None


def test_tracked_links_are_resolved(seloger_html: str) -> None:
    resolver = FakeResolver()
    listings = PARSERS["seloger"](resolve_link=resolver).parse(seloger_html)

    # Un seul lien résolu par annonce : celui de « Voir l'annonce » (jamais la désinscription).
    assert len(resolver.calls) == 5
    assert all(c.startswith("https://click.by.seloger.com/?qs=TEST") for c in resolver.calls)
    assert [x.external_id for x in listings] == [
        "2698DYIDB4E8",
        "286326005",
        "286326025",
        "286326033",
        "2639TIHNZCZY",
    ]

    maison = listings[0]
    assert maison.url.endswith("/sainte-gemmes-sur-loire-49130/2698DYIDB4E8")  # sans suivi
    assert maison.property_type == PropertyType.MAISON
    assert (maison.price, maison.living_area, maison.land_area) == (532800, 134, 534)
    assert maison.rooms == 5
    assert (maison.city, maison.postal_code) == ("Sainte-Gemmes-sur-Loire", "49130")
    assert maison.photos and maison.photos[0].startswith("https://cdnihddipa.cloudimg.io/")

    # Offre de constructeur : maison à construire, surface habitable déduite du prix au m².
    offre = listings[1]
    assert offre.url == "https://www.seloger-construire.com/detail/286326005"
    assert offre.property_type == PropertyType.MAISON
    assert offre.extra["offre"] == "terrain_maison"
    assert offre.title == "Terrain+Maison à La Possonnière 1 chambres"
    assert (offre.price, offre.living_area, offre.land_area) == (169197, 54, 833)
    assert (offre.rooms, offre.bedrooms) == (2, 1)
    assert (offre.city, offre.postal_code) == ("La Possonnière", "49170")

    dernier = listings[4]
    assert dernier.title == "Maison 6 pièces 98 m² – Le Louroux-Béconnais"
    assert (dernier.price, dernier.living_area, dernier.land_area) == (250000, 98, 469)
    assert dernier.postal_code == "49370"


def test_unresolved_links_raise(seloger_html: str) -> None:
    with pytest.raises(LinkResolutionError):
        PARSERS["seloger"]().parse(seloger_html)  # aucun résolveur
    with pytest.raises(LinkResolutionError, match="introuvable"):
        PARSERS["seloger"](resolve_link=FakeResolver([None])).parse(seloger_html)


def test_unknown_destination_is_kept(seloger_html: str) -> None:
    # Un autre site du portail, au format inconnu : l'annonce est gardée avec son adresse.
    targets: list[str | None] = [
        "https://www.belles-demeures.example/bien/abc?utm_source=crm",
        *REAL_TARGETS[1:],
    ]
    listings = PARSERS["seloger"](resolve_link=FakeResolver(targets)).parse(seloger_html)
    assert len(listings) == 5
    first = listings[0]
    assert first.url == "https://www.belles-demeures.example/bien/abc"
    assert first.external_id.startswith("url-") and len(first.external_id) == 20
    assert first.price == 532800


def _transport(calls: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.host == "click.by.seloger.com":
            return httpx.Response(302, headers={"Location": LISTING_URL.format(slug="a", id="X1")})
        return httpx.Response(200)

    return httpx.MockTransport(handler)


def test_resolver_reads_location_without_following() -> None:
    calls: list[str] = []
    client = httpx.Client(transport=_transport(calls))
    resolver = TrackingLinkResolver(("click.by.seloger.com",), "test", client=client)

    target = resolver("https://click.by.seloger.com/?qs=TEST001")
    assert target is not None and target.endswith("/a/X1?utm_source=crm-b2c&utm_medium=email")
    assert resolver("https://click.by.seloger.com/?qs=TEST001") == target  # en cache
    # Autres hôtes et HTTP simple : jamais contactés.
    assert resolver("https://www.seloger.com/annonce/achat/x/X1") is None
    assert resolver("http://click.by.seloger.com/?qs=TEST002") is None
    assert calls == ["https://click.by.seloger.com/?qs=TEST001"]


def test_resolver_network_error() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("délai dépassé", request=request)

    client = httpx.Client(transport=httpx.MockTransport(boom))
    resolver = TrackingLinkResolver(("click.by.seloger.com",), "test", client=client)
    with pytest.raises(ConnectorError, match="injoignable"):
        resolver("https://click.by.seloger.com/?qs=TEST001")


class OneMessageMailbox:
    def __init__(self, message: MailMessage) -> None:
        self.message = message

    def fetch(
        self, senders: list[str], since: object, skip: SkipFn, limit: int | None = None
    ) -> Iterator[MailMessage]:
        if not skip(self.message.message_id):
            yield self.message


def _message(html: str) -> MailMessage:
    return MailMessage(
        message_id="<alerte-seloger@alertes.seloger.com>",
        sender="annonces@alertes.seloger.com",
        subject="5 nouvelles annonces : Saint-Germain-des-Prés",
        received_at=datetime(2026, 12, 11, 14, 52, tzinfo=UTC),
        html=html,
        text="",
    )


def _connector(html: str) -> EmailAlertConnector:
    connector = EmailAlertConnector({"parser": "seloger", "sender_filters": ["seloger.com"]})
    connector.mailbox = OneMessageMailbox(_message(html))
    return connector


def test_connector_with_resolver(seloger_html: str) -> None:
    connector = _connector(seloger_html)
    connector.link_resolver = FakeResolver()
    result = connector.collect(CollectContext(settings=get_settings(), source_code="seloger"))
    assert len(result.listings) == 5
    assert result.messages[0].listings_found == 5 and result.messages[0].error is None


def test_connector_records_resolution_error(seloger_html: str) -> None:
    # Un échec de résolution est noté sur l'e-mail, qui sera relu à la collecte suivante.
    connector = _connector(seloger_html)
    connector.link_resolver = FakeResolver([None])
    result = connector.collect(CollectContext(settings=get_settings(), source_code="seloger"))
    assert result.listings == []
    assert result.messages[0].error and "LinkResolutionError" in result.messages[0].error


def test_single_listing_email(seloger_html: str) -> None:
    """E-mail « 1 annonce pour vous » : la carte ne doit pas englober l'en-tête et le pied de
    page de l'e-mail (titre « un mail par jour… », description avec l'adresse du destinataire)."""
    from selectolax.lexbor import LexborHTMLParser

    tree = LexborHTMLParser(seloger_html)
    cards = [
        t
        for t in tree.css("table.container-90")
        if len([a for a in t.css("a") if "Voir l" in a.text()]) == 1
    ]
    assert len(cards) == 5
    for card in cards[1:]:
        card.decompose()
    single = tree.html or ""

    listings = PARSERS["seloger"](resolve_link=FakeResolver()).parse(single)
    assert len(listings) == 1
    maison = listings[0]
    assert maison.title == "Maison 2024"
    assert (maison.price, maison.living_area, maison.land_area) == (532800, 134, 534)
    assert (maison.city, maison.postal_code) == ("Sainte-Gemmes-sur-Loire", "49130")
    assert maison.photos
    assert maison.description is not None
    assert "Trop de mails" not in maison.description
    assert "destinataire@foyer.fr" not in maison.description
    assert len(maison.description) < 300
