"""Empreinte des photos (dHash) : deux annonces d'un même bien réutilisent souvent la même photo,
recadrée ou recompressée. L'empreinte (64 bits) résiste à ces variations ; on compare deux
empreintes par leur distance de Hamming (nombre de bits différents).
"""

from io import BytesIO
from typing import Protocol

import httpx
from PIL import Image

from recherches_immo.core.logging import get_logger

log = get_logger(__name__)

MAX_BYTES = 8 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse les images démesurées (bombe de décompression)


class PhotoHasher(Protocol):
    def __call__(self, url: str) -> str | None: ...


def dhash(data: bytes) -> str | None:
    """Empreinte différentielle 8×8 (16 caractères hexadécimaux), ou None si illisible."""
    try:
        with Image.open(BytesIO(data)) as img:
            img.draft("L", (64, 64))  # décodage JPEG réduit : rapide et peu gourmand
            small = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
            pixels = list(small.getdata())
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    bits = 0
    for row in range(8):
        for col in range(8):
            left, right = pixels[row * 9 + col], pixels[row * 9 + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


class HttpPhotoHasher:
    """Télécharge la photo (8 Mo au plus) et en calcule l'empreinte. Toute erreur donne None :
    l'empreinte n'est qu'un indice de plus pour le dédoublonnage."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def __call__(self, url: str) -> str | None:
        if not url.startswith("https://"):
            return None
        try:
            with self.client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    return None
                if not resp.headers.get("content-type", "").startswith("image/"):
                    return None
                chunks: list[bytes] = []
                size = 0
                for chunk in resp.iter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        return None
                    chunks.append(chunk)
        except httpx.HTTPError as exc:
            log.info("photo.unavailable", url=url[:120], error=type(exc).__name__)
            return None
        return dhash(b"".join(chunks))
