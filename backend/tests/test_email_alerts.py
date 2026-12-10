from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest

from recherches_immo.connectors.base import CollectContext
from recherches_immo.connectors.email_alerts.connector import EmailAlertConnector
from recherches_immo.connectors.email_alerts.imap_client import (
    MailMessage,
    SkipFn,
    imap_date,
    to_mail_message,
)
from recherches_immo.connectors.email_alerts.parsers import PARSERS
from recherches_immo.core.config import get_settings
from recherches_immo.domain.enums import PropertyType


@pytest.fixture
def lbc_message(fixtures_dir: Path) -> MailMessage:
    raw = (fixtures_dir / "emails" / "leboncoin_alerte.eml").read_bytes()
    return to_mail_message(raw, "<fallback>")


def test_mime_parsing(lbc_message: MailMessage) -> None:
    assert lbc_message.message_id == "<alerte-lbc-0001@mail.leboncoin.fr>"
    assert lbc_message.sender == "noreply@mail.leboncoin.fr"
    assert lbc_message.subject is not None and "nouvelles annonces" in lbc_message.subject
    assert lbc_message.received_at is not None
    assert "ventes_immobilieres" in lbc_message.html


def test_leboncoin_parser(lbc_message: MailMessage) -> None:
    listings = {x.external_id: x for x in PARSERS["leboncoin"]().parse(lbc_message.html)}
    assert set(listings) == {"2876543210", "2876549999", "2876500001"}

    maison = listings["2876543210"]
    assert maison.url == "https://www.leboncoin.fr/ad/ventes_immobilieres/2876543210"
    assert maison.title == "Maison 5 pièces lumineuse avec jardin"
    assert maison.property_type == PropertyType.MAISON
    assert maison.price == 289000
    assert (maison.living_area, maison.land_area) == (120, 650)
    assert maison.rooms == 5
    assert (maison.city, maison.postal_code) == ("Avrillé", "49240")
    assert maison.photos == ["https://img.leboncoin.fr/api/v1/lbcpb1/images/aa/bb/photo1.jpg"]

    terrain = listings["2876549999"]
    assert terrain.property_type == PropertyType.TERRAIN
    assert terrain.price == 79500
    assert terrain.land_area == 812 and terrain.living_area is None
    assert terrain.rooms is None
    assert (terrain.city, terrain.postal_code) == ("Saint-Léger-de-Linnières", "49070")

    longere = listings["2876500001"]
    assert longere.property_type == PropertyType.MAISON
    assert longere.price == 165000
    assert longere.dpe == "F"
    assert longere.bedrooms == 3
    assert (longere.city, longere.postal_code) == ("Brissac Loire Aubance", "49320")


def test_leboncoin_text_fallback(lbc_message: MailMessage) -> None:
    listings = PARSERS["leboncoin"]().parse("", lbc_message.text)
    assert len(listings) == 1
    assert listings[0].price == 289000
    assert listings[0].living_area == 120


def test_seloger_parser(fixtures_dir: Path) -> None:
    html = (fixtures_dir / "emails" / "seloger_alerte.html").read_text()
    listings = {x.external_id: x for x in PARSERS["seloger"]().parse(html)}
    assert set(listings) == {"212345678", "212349999"}
    maison = listings["212345678"]
    assert maison.url == (
        "https://www.seloger.com/annonces/achat/maison/angers-49/lac-de-maine/212345678.htm"
    )
    assert (maison.price, maison.living_area, maison.rooms, maison.bedrooms) == (415000, 142, 6, 4)
    assert (maison.city, maison.postal_code) == ("Angers", "49000")
    assert maison.photos and maison.photos[0].endswith("photo.jpg")
    terrain = listings["212349999"]
    assert terrain.property_type == PropertyType.TERRAIN
    assert terrain.land_area == 540


def test_generic_parser_needs_regex(fixtures_dir: Path) -> None:
    html = (fixtures_dir / "emails" / "seloger_alerte.html").read_text()
    assert PARSERS["generic"]().parse(html) == []


class FakeMailbox:
    def __init__(self, messages: list[MailMessage]) -> None:
        self.messages = messages
        self.calls: list[tuple[list[str], date]] = []

    def fetch(
        self, senders: list[str], since: date, skip: SkipFn, limit: int | None = None
    ) -> Iterator[MailMessage]:
        self.calls.append((senders, since))
        for msg in self.messages[:limit]:
            if not skip(msg.message_id):
                yield msg


def test_email_connector_with_generic_regex(lbc_message: MailMessage) -> None:
    connector = EmailAlertConnector(
        {
            "parser": "generic",
            "sender_filters": ["leboncoin.fr"],
            "listing_url_regex": r"leboncoin\.fr/(?:ad/)?ventes_immobilieres/(\d+)",
        }
    )
    mailbox = FakeMailbox([lbc_message])
    connector.mailbox = mailbox
    seen = {"<deja-traite@x>"}
    ctx = CollectContext(
        settings=get_settings(), source_code="t", is_message_processed=lambda m: m in seen
    )
    result = connector.collect(ctx)
    assert len(result.listings) == 3
    assert result.messages[0].listings_found == 3
    assert result.listings[0].published_at == lbc_message.received_at
    assert mailbox.calls[0][0] == ["leboncoin.fr"]

    seen.add(lbc_message.message_id)
    assert connector.collect(ctx).listings == []


def test_email_connector_requires_imap_settings() -> None:
    from recherches_immo.connectors.base import ConnectorError

    connector = EmailAlertConnector({"parser": "leboncoin", "sender_filters": ["leboncoin.fr"]})
    with pytest.raises(ConnectorError, match="Boîte mail non configurée"):
        connector.collect(CollectContext(settings=get_settings(), source_code="t"))


@pytest.mark.parametrize(
    "config",
    [
        {"parser": "inconnu", "sender_filters": ["x.fr"]},
        {"parser": "leboncoin", "sender_filters": []},
        {"parser": "generic", "sender_filters": ["x.fr"], "listing_url_regex": "sans-groupe"},
        {"parser": "generic", "sender_filters": ["x.fr"], "listing_url_regex": "(non ferme"},
    ],
)
def test_email_config_validation(config: dict[str, object]) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        EmailAlertConnector.validate_config(config)


def test_imap_date() -> None:
    assert imap_date(date(2026, 3, 7)) == "07-Mar-2026"


class FakeImapConn:
    """Imite la partie d'imaplib.IMAP4 utilisée par ImapMailbox.fetch."""

    def __init__(self, messages: dict[str, bytes]) -> None:
        self.messages = messages
        self.body_fetches: list[str] = []

    def uid(self, command: str, *args: str) -> tuple[str, list[object]]:
        if command == "SEARCH":
            return "OK", [" ".join(self.messages).encode()]
        uid_set, what = args
        if "HEADER.FIELDS" in what:
            data: list[object] = []
            for uid in uid_set.split(","):
                raw = self.messages[uid]
                head = b"\r\n".join(
                    line
                    for line in raw.split(b"\r\n\r\n")[0].split(b"\r\n")
                    if line.lower().startswith((b"from:", b"message-id:"))
                )
                data += [(f"{uid} (UID {uid} BODY[HEADER] {{1}}".encode(), head + b"\r\n"), b")"]
            return "OK", data
        self.body_fetches.append(uid_set)
        return "OK", [
            (f"{uid_set} (UID {uid_set} BODY[] {{1}}".encode(), self.messages[uid_set]),
            b")",
        ]


def test_imap_mailbox_filters_sender_and_skips_processed(
    fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import contextmanager

    from recherches_immo.connectors.email_alerts.imap_client import ImapMailbox

    lbc = (fixtures_dir / "emails" / "leboncoin_alerte.eml").read_bytes().replace(b"\n", b"\r\n")
    other = lbc.replace(b"noreply@mail.leboncoin.fr", b"news@autre-site.fr").replace(
        b"<alerte-lbc-0001@", b"<autre-0002@"
    )
    second = lbc.replace(b"<alerte-lbc-0001@", b"<alerte-lbc-0003@")
    conn = FakeImapConn({"1": lbc, "2": other, "3": second})
    mailbox = ImapMailbox("imap.test", 993, "u", "p")

    @contextmanager
    def fake_connect():  # type: ignore[no-untyped-def]
        yield conn

    monkeypatch.setattr(mailbox, "_connect", fake_connect)
    got = list(
        mailbox.fetch(
            ["LEBONCOIN.fr"], date(2026, 12, 1), skip=lambda m: m.startswith("<alerte-lbc-0003")
        )
    )
    assert [m.message_id for m in got] == ["<alerte-lbc-0001@mail.leboncoin.fr>"]
    assert conn.body_fetches == ["1"]  # ni l'autre expéditeur, ni l'e-mail déjà traité
    assert got[0].html and "ventes_immobilieres" in got[0].html


def test_imap_senders_since(fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import contextmanager

    from recherches_immo.connectors.email_alerts.imap_client import ImapMailbox

    lbc = (fixtures_dir / "emails" / "leboncoin_alerte.eml").read_bytes().replace(b"\n", b"\r\n")
    conn = FakeImapConn({"1": lbc, "2": lbc.replace(b"mail.leboncoin.fr>", b"seloger.com>")})
    mailbox = ImapMailbox("imap.test", 993, "u", "p")

    @contextmanager
    def fake_connect():  # type: ignore[no-untyped-def]
        yield conn

    monkeypatch.setattr(mailbox, "_connect", fake_connect)
    senders = mailbox.senders_since(date(2026, 12, 1))
    assert sorted(senders) == [
        "leboncoin <noreply@mail.leboncoin.fr>",
        "leboncoin <noreply@seloger.com>",
    ]
    assert conn.body_fetches == []  # aucun corps téléchargé
