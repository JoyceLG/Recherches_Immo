import re

from recherches_immo.connectors.email_alerts.parsers.base import AlertParser


class SelogerParser(AlertParser):
    key = "seloger"
    label = "SeLoger"
    # https://www.seloger.com/annonces/achat/maison/angers-49/centre-ville/212345678.htm
    listing_url_re = re.compile(r"seloger\.com/annonces/achat[^\s\"'<>?#]*?/(\d{6,})\.htm")
