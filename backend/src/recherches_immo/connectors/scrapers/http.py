"""Client HTTP « poli » pour le scraping léger : robots.txt, délai par domaine, taille bornée."""

import time
import urllib.robotparser
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx

from recherches_immo.connectors.base import ConnectorError

MAX_BYTES = 3_000_000


class PoliteHttpClient:
    def __init__(
        self,
        user_agent: str,
        timeout: float = 20.0,
        min_delay_s: float = 5.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.min_delay_s = min_delay_s
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Language": "fr-FR,fr;q=0.9"},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last_request: dict[str, float] = {}
        self._sleep = sleep or time.sleep

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "PoliteHttpClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                resp = self._client.get(urljoin(origin, "/robots.txt"))
                if resp.status_code >= 400:
                    parser = None  # pas de robots.txt : tout est permis
                else:
                    assert parser is not None
                    parser.parse(resp.text.splitlines())
            except httpx.HTTPError:
                parser = None
            self._robots[origin] = parser
        return self._robots[origin]

    def allowed(self, url: str) -> bool:
        robots = self._robots_for(url)
        return robots is None or robots.can_fetch(self.user_agent, url)

    def _throttle(self, url: str) -> None:
        host = urlsplit(url).netloc
        last = self._last_request.get(host)
        if last is not None:
            wait = self.min_delay_s - (time.monotonic() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request[host] = time.monotonic()

    def get_text(self, url: str) -> str:
        if not self.allowed(url):
            raise ConnectorError(f"Accès interdit par robots.txt : {url}")
        self._throttle(url)
        try:
            resp = self._client.get(url)
        except httpx.HTTPError as exc:
            raise ConnectorError(f"Erreur réseau sur {url} : {exc}") from exc
        if resp.status_code in (401, 403, 429):
            raise ConnectorError(
                f"Le site refuse l'accès ({resp.status_code}) : {url}. Source à espacer ou "
                "à passer en alerte e-mail."
            )
        if resp.status_code >= 400:
            raise ConnectorError(f"HTTP {resp.status_code} sur {url}")
        if len(resp.content) > MAX_BYTES:
            raise ConnectorError(f"Page trop volumineuse : {url}")
        return resp.text
