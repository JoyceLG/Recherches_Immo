"""Connecteur « alertes e-mail » : lit les alertes d'un portail dans la boîte IMAP dédiée."""

import re
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field, field_validator

from recherches_immo.connectors.base import (
    CollectContext,
    CollectResult,
    Connector,
    ConnectorError,
    ProcessedMessage,
)
from recherches_immo.connectors.email_alerts.imap_client import ImapMailbox, Mailbox
from recherches_immo.connectors.email_alerts.links import TrackingLinkResolver
from recherches_immo.connectors.email_alerts.parsers import PARSERS, AlertParser
from recherches_immo.connectors.email_alerts.parsers.base import LinkResolver
from recherches_immo.connectors.registry import register
from recherches_immo.core.config import Settings
from recherches_immo.domain.enums import SourceKind


class EmailAlertConfig(BaseModel):
    parser: str = Field(description="Parser du portail : " + ", ".join(sorted(PARSERS)))
    sender_filters: list[str] = Field(
        min_length=1,
        description="Expéditeurs à lire (adresse ou domaine, ex. leboncoin.fr)",
    )
    listing_url_regex: str | None = Field(
        default=None,
        description="Parser générique : regex des liens d'annonce, groupe 1 = identifiant",
    )

    @field_validator("parser")
    @classmethod
    def _known_parser(cls, v: str) -> str:
        if v not in PARSERS:
            raise ValueError(f"Parser inconnu : {v}")
        return v

    @field_validator("listing_url_regex")
    @classmethod
    def _valid_regex(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                if re.compile(v).groups < 1:
                    raise ValueError("La regex doit contenir un groupe capturant l'identifiant.")
            except re.error as exc:
                raise ValueError(f"Regex invalide : {exc}") from exc
        return v


def mailbox_from_settings(settings: Settings) -> Mailbox:
    if not settings.imap_configured:
        raise ConnectorError(
            "Boîte mail non configurée : renseignez IMAP_HOST, IMAP_USER et IMAP_PASSWORD."
        )
    assert settings.imap_host and settings.imap_user and settings.imap_password
    return ImapMailbox(
        host=settings.imap_host,
        port=settings.imap_port,
        user=settings.imap_user,
        password=settings.imap_password.get_secret_value(),
        folder=settings.imap_folder,
        use_ssl=settings.imap_ssl,
    )


@register
class EmailAlertConnector(Connector):
    key = "email_alert"
    kind = SourceKind.EMAIL_ALERT
    label = "Alertes e-mail d'un portail"
    description = (
        "Lit les e-mails d'alerte envoyés par le portail à la boîte dédiée et en extrait les "
        "annonces. Créez l'alerte sur le site du portail avec l'adresse de cette boîte."
    )
    config_model = EmailAlertConfig
    config: EmailAlertConfig

    # Injectables pour les tests.
    mailbox: Mailbox | None = None
    link_resolver: LinkResolver | None = None

    def build_parser(self, resolve_link: LinkResolver | None = None) -> AlertParser:
        cls = PARSERS[self.config.parser]
        regex = re.compile(self.config.listing_url_regex) if self.config.listing_url_regex else None
        return cls(regex, resolve_link=resolve_link)

    def collect(self, ctx: CollectContext) -> CollectResult:
        mailbox = self.mailbox or mailbox_from_settings(ctx.settings)
        cls = PARSERS[self.config.parser]
        own_resolver: TrackingLinkResolver | None = None
        resolver = self.link_resolver
        if resolver is None and cls.tracking_hosts:
            own_resolver = TrackingLinkResolver(
                cls.tracking_hosts, ctx.settings.http_user_agent, ctx.settings.http_timeout_s
            )
            resolver = own_resolver
        try:
            return self._collect(ctx, mailbox, self.build_parser(resolver))
        finally:
            if own_resolver is not None:
                own_resolver.close()

    def _collect(self, ctx: CollectContext, mailbox: Mailbox, parser: AlertParser) -> CollectResult:
        since = (datetime.now(UTC) - timedelta(days=ctx.settings.imap_lookback_days)).date()
        result = CollectResult()
        messages = mailbox.fetch(
            self.config.sender_filters,
            since,
            skip=ctx.is_message_processed,
            limit=3 if ctx.dry_run else None,
        )
        for msg in messages:
            try:
                listings = parser.parse(msg.html, msg.text)
                error = None
            except Exception as exc:  # un e-mail illisible ne doit pas bloquer les autres
                listings, error = [], f"{type(exc).__name__}: {exc}"
                result.warnings.append(f"E-mail {msg.message_id} : {error}")
            for listing in listings:
                listing.extra.setdefault("email_subject", msg.subject)
                if listing.published_at is None:
                    listing.published_at = msg.received_at
            result.listings.extend(listings)
            result.messages.append(
                ProcessedMessage(
                    message_id=msg.message_id,
                    sender=msg.sender,
                    subject=msg.subject,
                    received_at=msg.received_at,
                    listings_found=len(listings),
                    error=error,
                )
            )
        return result
