"""Lecture IMAP générique (aucune dépendance à un fournisseur).

La boîte est ouverte en lecture seule (EXAMINE) : rien n'est marqué ni déplacé. L'idempotence est
assurée par la table `processed_emails` (Message-ID déjà traités).
"""

import email
import email.policy
import imaplib
import re
import ssl
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from typing import Protocol

from recherches_immo.connectors.base import ConnectorError

_UID_RE = re.compile(rb"UID (\d+)")
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass
class MailMessage:
    message_id: str
    sender: str | None
    subject: str | None
    received_at: datetime | None
    html: str
    text: str


SkipFn = Callable[[str], bool]


class Mailbox(Protocol):
    def fetch(
        self, senders: list[str], since: date, skip: SkipFn, limit: int | None = None
    ) -> Iterator[MailMessage]: ...


def imap_date(d: date) -> str:
    return f"{d.day:02d}-{_MONTHS[d.month - 1]}-{d.year}"


def to_mail_message(raw: bytes, fallback_id: str) -> MailMessage:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    assert isinstance(msg, EmailMessage)
    message_id = (msg.get("Message-ID") or "").strip() or fallback_id
    sender = parseaddr(str(msg.get("From") or ""))[1] or None
    received_at = None
    if msg.get("Date"):
        try:
            received_at = parsedate_to_datetime(str(msg["Date"]))
        except (TypeError, ValueError):
            received_at = None
    html_part = msg.get_body(preferencelist=("html",))
    text_part = msg.get_body(preferencelist=("plain",))
    html = html_part.get_content() if html_part is not None else ""
    text = text_part.get_content() if text_part is not None else ""
    return MailMessage(
        message_id=message_id,
        sender=sender,
        subject=str(msg.get("Subject") or "") or None,
        received_at=received_at,
        html=html,
        text=text,
    )


class ImapMailbox:
    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        folder: str = "INBOX",
        use_ssl: bool = True,
        timeout: float = 30.0,
    ) -> None:
        self.host, self.port, self.user, self.password = host, port, user, password
        self.folder, self.use_ssl, self.timeout = folder, use_ssl, timeout

    @contextmanager
    def _connect(self) -> Iterator[imaplib.IMAP4]:
        try:
            conn: imaplib.IMAP4
            if self.use_ssl:
                conn = imaplib.IMAP4_SSL(
                    self.host,
                    self.port,
                    ssl_context=ssl.create_default_context(),
                    timeout=self.timeout,
                )
            else:
                conn = imaplib.IMAP4(self.host, self.port, timeout=self.timeout)
                # Chiffrement opportuniste : STARTTLS si le serveur le propose (réseau local).
                if "STARTTLS" in conn.capabilities:
                    conn.starttls(ssl_context=ssl.create_default_context())
            conn.login(self.user, self.password)
        except (OSError, imaplib.IMAP4.error) as exc:
            raise ConnectorError(f"Connexion IMAP impossible : {exc}") from exc
        try:
            status, _ = conn.select(_quote(self.folder), readonly=True)
            if status != "OK":
                raise ConnectorError(f"Dossier IMAP introuvable : {self.folder}")
            yield conn
        finally:
            with suppress(OSError, imaplib.IMAP4.error):
                conn.logout()

    def fetch(
        self, senders: list[str], since: date, skip: SkipFn, limit: int | None = None
    ) -> Iterator[MailMessage]:
        """E-mails reçus depuis `since` dont l'expéditeur contient l'un des filtres.

        Le filtrage par expéditeur est fait ici plutôt que par une recherche IMAP « FROM »,
        dont le comportement (correspondance partielle ou non) varie selon les serveurs.
        """
        wanted = [s.lower() for s in senders if s.strip()]
        with self._connect() as conn:
            status, data = conn.uid("SEARCH", "SINCE", imap_date(since))
            if status != "OK" or not data or not data[0]:
                return
            uids = data[0].decode().split()
            headers = self._fetch_headers(conn, uids)
            count = 0
            for uid in sorted(headers, key=int, reverse=True):  # les plus récents d'abord
                sender, mid = headers[uid]
                if not any(w in sender for w in wanted):
                    continue
                if skip(mid or f"<uid-{uid}@{self.host}/{self.folder}>"):
                    continue
                status, body = conn.uid("FETCH", uid, "(BODY.PEEK[])")
                if status != "OK":
                    continue
                yield to_mail_message(_first_bytes(body), f"<uid-{uid}@{self.host}/{self.folder}>")
                count += 1
                if limit is not None and count >= limit:
                    return

    def senders_since(self, since: date) -> list[str]:
        """Expéditeurs (en minuscules) des e-mails reçus depuis `since`, sans rien modifier.

        Sert au diagnostic de la configuration (commande `check-imap`).
        """
        with self._connect() as conn:
            status, data = conn.uid("SEARCH", "SINCE", imap_date(since))
            if status != "OK" or not data or not data[0]:
                return []
            headers = self._fetch_headers(conn, data[0].decode().split())
            return [sender for sender, _mid in headers.values()]

    @staticmethod
    def _fetch_headers(conn: imaplib.IMAP4, uids: list[str]) -> dict[str, tuple[str, str]]:
        """UID → (expéditeur en minuscules, Message-ID), par lots."""
        result: dict[str, tuple[str, str]] = {}
        for i in range(0, len(uids), 200):
            batch = ",".join(uids[i : i + 200])
            status, data = conn.uid("FETCH", batch, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID FROM)])")
            if status != "OK":
                continue
            for item in data or []:
                if not (isinstance(item, tuple) and len(item) >= 2):
                    continue
                m = _UID_RE.search(item[0])
                if not m:
                    continue
                headers = email.message_from_bytes(item[1])
                result[m.group(1).decode()] = (
                    str(headers.get("From", "")).lower(),
                    str(headers.get("Message-ID", "")).strip(),
                )
        return result


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _first_bytes(data: list[object] | None) -> bytes:
    for item in data or []:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
            return item[1]
    return b""
