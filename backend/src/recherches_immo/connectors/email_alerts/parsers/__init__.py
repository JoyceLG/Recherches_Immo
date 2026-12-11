"""Parsers d'e-mails d'alerte, un par portail."""

from recherches_immo.connectors.email_alerts.parsers.base import AlertParser
from recherches_immo.connectors.email_alerts.parsers.generic import GenericParser
from recherches_immo.connectors.email_alerts.parsers.leboncoin import LeboncoinParser
from recherches_immo.connectors.email_alerts.parsers.seloger import SelogerParser

PARSERS: dict[str, type[AlertParser]] = {
    p.key: p for p in (LeboncoinParser, SelogerParser, GenericParser)
}

__all__ = ["PARSERS", "AlertParser"]
