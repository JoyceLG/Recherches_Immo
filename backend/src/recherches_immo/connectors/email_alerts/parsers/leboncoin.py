import re

from recherches_immo.connectors.email_alerts.parsers.base import AlertParser


class LeboncoinParser(AlertParser):
    key = "leboncoin"
    label = "Leboncoin"
    # https://www.leboncoin.fr/ad/ventes_immobilieres/2876543210 (format actuel)
    # https://www.leboncoin.fr/ventes_immobilieres/2876543210.htm (ancien format)
    listing_url_re = re.compile(r"leboncoin\.fr/(?:ad/)?ventes_immobilieres/(\d{6,})")
    canonical_url = "https://www.leboncoin.fr/ad/ventes_immobilieres/{id}"
