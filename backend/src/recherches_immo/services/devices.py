"""Appareils de confiance : le code TOTP n'y est redemandé que tous les X jours.

Le navigateur garde un jeton aléatoire dans le cookie `ri_device` (HttpOnly, limité aux routes
de connexion). La base n'en conserve que l'empreinte SHA-256. Le mot de passe reste toujours
demandé. Un changement de mot de passe ou une réinitialisation de la 2FA incrémente
`users.token_version` et révoque ainsi tous les appareils.
"""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.core.config import get_settings
from recherches_immo.domain.models import AppSetting, TrustedDevice, User

DEVICE_COOKIE = "ri_device"
SECURITY_KEY = "security"


def trusted_device_days(db: Session) -> int:
    """Durée de confiance (jours) réglée par l'administrateur ; 0 = fonction désactivée."""
    row = db.get(AppSetting, SECURITY_KEY)
    value = (row.value or {}).get("trusted_device_days") if row else None
    return int(value) if value is not None else get_settings().trusted_device_days


def set_trusted_device_days(db: Session, days: int) -> None:
    row = db.get(AppSetting, SECURITY_KEY)
    if row is None:
        db.add(AppSetting(key=SECURITY_KEY, value={"trusted_device_days": days}))
    else:
        row.value = {**(row.value or {}), "trusted_device_days": days}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def device_label(user_agent: str | None) -> str:
    """« Firefox sur Windows » à partir de l'en-tête User-Agent."""
    ua = user_agent or ""
    browser = next(
        (
            name
            for pattern, name in (
                (r"Edg/", "Edge"),
                (r"OPR/|Opera", "Opera"),
                (r"SamsungBrowser", "Samsung Internet"),
                (r"Firefox/|FxiOS", "Firefox"),
                (r"Chrome/|CriOS", "Chrome"),
                (r"Safari/", "Safari"),
            )
            if re.search(pattern, ua)
        ),
        "Navigateur",
    )
    system = next(
        (
            name
            for pattern, name in (
                (r"Android", "Android"),
                (r"iPhone|iPad|iPod", "iOS"),
                (r"Windows", "Windows"),
                (r"Mac OS X|Macintosh", "macOS"),
                (r"Linux", "Linux"),
            )
            if re.search(pattern, ua)
        ),
        "système inconnu",
    )
    return f"{browser} sur {system}"


def find_device(db: Session, user: User, token: str | None) -> TrustedDevice | None:
    if not token:
        return None
    device = db.scalar(select(TrustedDevice).where(TrustedDevice.token_hash == _hash(token)))
    if device is None or device.user_id != user.id or device.token_version != user.token_version:
        return None
    return device


def is_trusted(db: Session, device: TrustedDevice | None, now: datetime | None = None) -> bool:
    days = trusted_device_days(db)
    if device is None or days <= 0:
        return False
    now = now or datetime.now(UTC)
    return now - device.totp_verified_at < timedelta(days=days)


def expires_at(db: Session, device: TrustedDevice) -> datetime:
    return device.totp_verified_at + timedelta(days=trusted_device_days(db))


def trust_device(
    db: Session, user: User, existing: TrustedDevice | None, user_agent: str | None
) -> tuple[TrustedDevice, str | None]:
    """Après un code TOTP valide : prolonge l'appareil connu, ou en crée un.
    Retourne l'appareil et le nouveau jeton à poser dans le cookie (None si inchangé)."""
    now = datetime.now(UTC)
    if existing is not None:
        existing.totp_verified_at = now
        existing.last_used_at = now
        return existing, None
    token = secrets.token_urlsafe(32)
    device = TrustedDevice(
        user_id=user.id,
        token_hash=_hash(token),
        label=device_label(user_agent),
        token_version=user.token_version,
        created_at=now,
        totp_verified_at=now,
        last_used_at=now,
    )
    db.add(device)
    return device, token
