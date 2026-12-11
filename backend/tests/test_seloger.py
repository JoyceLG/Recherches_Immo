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


class FakeResolver:
    """Associe chaque lien de suivi à une annonce, dans l'ordre de l'e-mail."""

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def __call__(self, url: str) -> str | None:
        self.calls.append(url)
        if self.fail:
            return None
        n = len(self.calls)
        return LISTING_URL.format(slug=f"ville-4900{n}", id=f"2698TEST{n:04d}")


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
    assert parser.match_url("https://www.seloger.com/annonce/achat/") is None


def test_tracked_links_are_resolved(seloger_html: str) -> None:
    resolver = FakeResolver()
    listings = PARSERS["seloger"](resolve_link=resolver).parse(seloger_html)

    # Un seul lien résolu par annonce : celui de « Voir l'annonce » (jamais la désinscription).
    assert len(resolver.calls) == 5
    assert all(c.startswith("https://click.by.seloger.com/?qs=TEST") for c in resolver.calls)
    assert [x.external_id for x in listings] == [f"2698TEST{n:04d}" for n in range(1, 6)]

    maison = listings[0]
    assert maison.url.endswith("/ville-49001/2698TEST0001")  # sans les paramètres de suivi
    assert maison.property_type == PropertyType.MAISON
    assert (maison.price, maison.living_area, maison.land_area) == (532800, 134, 534)
    assert maison.rooms == 5
    assert (maison.city, maison.postal_code) == ("Sainte-Gemmes-sur-Loire", "49130")
    assert maison.photos and maison.photos[0].startswith("https://cdnihddipa.cloudimg.io/")

    # Offre de constructeur : maison à construire, surface habitable déduite du prix au m².
    offre = listings[1]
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
        PARSERS["seloger"](resolve_link=FakeResolver(fail=True)).parse(seloger_html)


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
    connector.link_resolver = FakeResolver(fail=True)
    result = connector.collect(CollectContext(settings=get_settings(), source_code="seloger"))
    assert result.listings == []
    assert result.messages[0].error and "LinkResolutionError" in result.messages[0].error
