"""Résolution des liens de suivi des e-mails d'alerte.

Une seule requête vers le service de suivi, sans suivre la redirection : on lit l'adresse de
destination dans l'en-tête `Location`, sans jamais charger la page du portail (protégée par
des anti-bots). C'est l'équivalent d'un clic sur « Voir l'annonce » dans l'e-mail.
"""

from urllib.parse import urlsplit

import httpx

from recherches_immo.connectors.base import ConnectorError


class TrackingLinkResolver:
    def __init__(
        self,
        hosts: tuple[str, ...],
        user_agent: str,
        timeout: float = 20.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.hosts = {h.lower() for h in hosts}
        self._own_client = client is None
        self.client = client or httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": user_agent, "Accept-Language": "fr-FR,fr;q=0.9"},
        )
        self._cache: dict[str, str | None] = {}

    def __call__(self, url: str) -> str | None:
        if url in self._cache:
            return self._cache[url]
        parts = urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").lower() not in self.hosts:
            return None
        try:
            response = self.client.get(url, follow_redirects=False)
        except httpx.HTTPError as exc:
            raise ConnectorError(f"Service de suivi injoignable ({type(exc).__name__}).") from exc
        target = response.headers.get("location") if response.is_redirect else None
        self._cache[url] = target
        return target

    def close(self) -> None:
        if self._own_client:
            self.client.close()
