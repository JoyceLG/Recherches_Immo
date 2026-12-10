import re

from recherches_immo.connectors.email_alerts.parsers.base import AlertParser


class GenericParser(AlertParser):
    """Parser configurable : la regex des liens d'annonce est fournie par la source."""

    key = "generic"
    label = "Générique (expression régulière configurable)"
    listing_url_re = re.compile(r"(?!)")  # ne reconnaît rien tant que non configuré
