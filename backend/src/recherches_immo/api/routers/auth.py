"""Connexion en deux étapes : mot de passe puis code TOTP.

La configuration de la 2FA est obligatoire au premier accès.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response, status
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
from recherches_immo.domain.models import User
from recherches_immo.schemas.user import (
    AuthState,
    LoginIn,
    PasswordChangeIn,
    TotpCodeIn,
    TotpSetupOut,
    UserOut,
)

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


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _full_login(response: Response, db: DbSession, user: User) -> AuthState:
    user.last_login_at = datetime.now(UTC)
    db.commit()
    _set_session(response, user, SessionStage.FULL)
    return AuthState(stage=SessionStage.FULL, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthState)
def login(body: LoginIn, request: Request, response: Response, db: DbSession) -> AuthState:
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
        _set_session(response, user, SessionStage.TOTP_PENDING)
        return AuthState(stage=SessionStage.TOTP_PENDING)
    if get_settings().require_totp:
        _set_session(response, user, SessionStage.TOTP_ENROLL)
        return AuthState(stage=SessionStage.TOTP_ENROLL)
    return _full_login(response, db, user)


@router.post("/totp/verify", response_model=AuthState)
def totp_verify(
    body: TotpCodeIn, response: Response, db: DbSession, partial: PartialUser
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


@router.post("/password", response_model=AuthState)
def change_password(
    body: PasswordChangeIn, response: Response, db: DbSession, user: CurrentUser
) -> AuthState:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # déconnecte les autres sessions
    return _full_login(response, db, user)
