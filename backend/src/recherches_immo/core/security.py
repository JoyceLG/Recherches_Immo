"""Mots de passe (argon2), TOTP, jetons de session et limitation des tentatives de connexion."""

import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import jwt
import pyotp
import segno
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from recherches_immo.core.config import get_settings

_hasher = PasswordHasher()
JWT_ALGORITHM = "HS256"
SESSION_COOKIE = "ri_session"


class SessionStage(StrEnum):
    """Étape d'authentification portée par le jeton de session."""

    TOTP_PENDING = "totp_pending"  # mot de passe validé, code TOTP attendu
    TOTP_ENROLL = "totp_enroll"  # mot de passe validé, 2FA à configurer avant tout accès
    FULL = "full"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 12:
        raise ValueError("Le mot de passe doit contenir au moins 12 caractères.")


# --- TOTP -----------------------------------------------------------------------------------


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, account: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account, issuer_name=get_settings().app_name)


def totp_qr_svg(uri: str) -> str:
    return segno.make(uri, error="m").svg_inline(scale=5)


def verify_totp(secret: str, code: str) -> bool:
    code = code.strip().replace(" ", "")
    if not code.isdigit():
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


# --- Jetons de session ----------------------------------------------------------------------


@dataclass(frozen=True)
class SessionClaims:
    user_id: int
    stage: SessionStage
    token_version: int


def create_session_token(user_id: int, stage: SessionStage, token_version: int) -> str:
    settings = get_settings()
    ttl = (
        timedelta(hours=settings.session_hours)
        if stage == SessionStage.FULL
        else timedelta(minutes=10)
    )
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "stage": stage.value,
        "tv": token_version,
        "iat": now,
        "exp": now + ttl,
    }
    return jwt.encode(payload, settings.secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_session_token(token: str) -> SessionClaims | None:
    try:
        payload = jwt.decode(
            token, get_settings().secret_key.get_secret_value(), algorithms=[JWT_ALGORITHM]
        )
        return SessionClaims(
            user_id=int(payload["sub"]),
            stage=SessionStage(payload["stage"]),
            token_version=int(payload.get("tv", 0)),
        )
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


# --- Limitation des tentatives --------------------------------------------------------------


class LoginThrottle:
    """Verrouillage temporaire après trop d'échecs, par clé (IP et identifiant).

    En mémoire : suffisant car l'API tourne avec un seul processus uvicorn.
    """

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _window(self) -> float:
        return get_settings().login_lockout_minutes * 60.0

    def is_locked(self, *keys: str) -> bool:
        limit = get_settings().login_max_failures
        now = time.monotonic()
        with self._lock:
            for key in keys:
                recent = [t for t in self._failures.get(key, []) if now - t < self._window()]
                self._failures[key] = recent
                if len(recent) >= limit:
                    return True
        return False

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                self._failures.setdefault(key, []).append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)


login_throttle = LoginThrottle()
