"""Connexion en deux étapes : mot de passe puis code TOTP.

La configuration de la 2FA est obligatoire au premier accès.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from sqlalchemy import func, select

from recherches_immo.api.deps import CurrentUser, DbSession, PartialUser
from recherches_immo.core.config import get_settings
from recherches_immo.core.security import (
    SESSION_COOKIE,
    SessionStage,
    create_session_token,
    hash_password,
    login_throttle,
    new_totp_secret,
    totp_qr_svg,
    totp_uri,
    verify_password,
    verify_totp,
)
from recherches_immo.domain.models import TrustedDevice, User
from recherches_immo.schemas.user import (
    AuthState,
    DeviceOut,
    LoginIn,
    PasswordChangeIn,
    TotpCodeIn,
    TotpSetupOut,
    UserOut,
)
from recherches_immo.services import devices

router = APIRouter(prefix="/auth", tags=["auth"])

_BAD_CREDENTIALS = "Identifiants invalides."
_LOCKED = "Trop de tentatives. Réessayez dans quelques minutes."


def _set_session(response: Response, user: User, stage: SessionStage) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        create_session_token(user.id, stage, user.token_version),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api",
        max_age=settings.session_hours * 3600 if stage == SessionStage.FULL else 600,
    )


DeviceCookie = Annotated[str | None, Cookie(alias=devices.DEVICE_COOKIE)]


def _set_device_cookie(response: Response, token: str, days: int) -> None:
    response.set_cookie(
        devices.DEVICE_COOKIE,
        token,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="strict",
        path="/api/auth",
        max_age=days * 86400,
    )


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _full_login(response: Response, db: DbSession, user: User) -> AuthState:
    user.last_login_at = datetime.now(UTC)
    db.commit()
    _set_session(response, user, SessionStage.FULL)
    return AuthState(stage=SessionStage.FULL, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthState)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: DbSession,
    ri_device: DeviceCookie = None,
) -> AuthState:
    email = body.email.lower()
    keys = (f"ip:{_client_ip(request)}", f"user:{email}")
    if login_throttle.is_locked(*keys):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _LOCKED)
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        login_throttle.record_failure(*keys)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _BAD_CREDENTIALS)
    login_throttle.reset(*keys)

    if user.totp_enabled:
        device = devices.find_device(db, user, ri_device)
        if devices.is_trusted(db, device):
            assert device is not None
            device.last_used_at = datetime.now(UTC)
            return _full_login(response, db, user)
        _set_session(response, user, SessionStage.TOTP_PENDING)
        return AuthState(
            stage=SessionStage.TOTP_PENDING,
            trusted_device_days=devices.trusted_device_days(db),
        )
    if get_settings().require_totp:
        _set_session(response, user, SessionStage.TOTP_ENROLL)
        return AuthState(stage=SessionStage.TOTP_ENROLL)
    return _full_login(response, db, user)


@router.post("/totp/verify", response_model=AuthState)
def totp_verify(
    body: TotpCodeIn,
    request: Request,
    response: Response,
    db: DbSession,
    partial: PartialUser,
    ri_device: DeviceCookie = None,
) -> AuthState:
    user, stage = partial
    if stage != SessionStage.TOTP_PENDING or not user.totp_secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Aucune vérification en attente.")
    key = f"totp:{user.id}"
    if login_throttle.is_locked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _LOCKED)
    if not verify_totp(user.totp_secret, body.code):
        login_throttle.record_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code invalide.")
    login_throttle.reset(key)
    existing = devices.find_device(db, user, ri_device)
    days = devices.trusted_device_days(db)
    if body.trust_device and days > 0:
        _, token = devices.trust_device(db, user, existing, request.headers.get("user-agent"))
        if token:
            _set_device_cookie(response, token, days)
    elif existing is not None:
        db.delete(existing)  # l'utilisateur ne fait plus confiance à cet appareil
    return _full_login(response, db, user)


@router.post("/totp/setup", response_model=TotpSetupOut)
def totp_setup(db: DbSession, partial: PartialUser) -> TotpSetupOut:
    """Génère un nouveau secret (non actif tant qu'il n'est pas confirmé par un code)."""
    user, stage = partial
    if stage == SessionStage.TOTP_PENDING or user.totp_enabled:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "La double authentification est déjà active."
        )
    user.totp_secret = new_totp_secret()
    db.commit()
    uri = totp_uri(user.totp_secret, user.email)
    return TotpSetupOut(secret=user.totp_secret, otpauth_uri=uri, qr_svg=totp_qr_svg(uri))


@router.post("/totp/enable", response_model=AuthState)
def totp_enable(
    body: TotpCodeIn, response: Response, db: DbSession, partial: PartialUser
) -> AuthState:
    user, stage = partial
    if stage == SessionStage.TOTP_PENDING or user.totp_enabled or not user.totp_secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lancez d'abord la configuration.")
    if not verify_totp(user.totp_secret, body.code):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code invalide.")
    user.totp_enabled = True
    user.token_version += 1
    return _full_login(response, db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(
    db: DbSession, user: CurrentUser, ri_device: DeviceCookie = None
) -> list[DeviceOut]:
    current = devices.find_device(db, user, ri_device)
    rows = db.scalars(
        select(TrustedDevice)
        .where(
            TrustedDevice.user_id == user.id,
            TrustedDevice.token_version == user.token_version,
        )
        .order_by(TrustedDevice.last_used_at.desc())
    )
    return [
        DeviceOut(
            id=d.id,
            label=d.label,
            created_at=d.created_at,
            last_used_at=d.last_used_at,
            expires_at=devices.expires_at(db, d),
            current=current is not None and current.id == d.id,
        )
        for d in rows
    ]


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_device(device_id: int, db: DbSession, user: CurrentUser) -> None:
    device = db.get(TrustedDevice, device_id)
    if device is None or device.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appareil introuvable.")
    db.delete(device)
    db.commit()


@router.post("/password", response_model=AuthState)
def change_password(
    body: PasswordChangeIn, response: Response, db: DbSession, user: CurrentUser
) -> AuthState:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # déconnecte les autres sessions
    return _full_login(response, db, user)
