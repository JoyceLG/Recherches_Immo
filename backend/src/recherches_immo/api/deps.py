"""Dépendances FastAPI : session BDD, utilisateur courant, rôles."""

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from recherches_immo.core.db import get_db
from recherches_immo.core.security import (
    SESSION_COOKIE,
    SessionClaims,
    SessionStage,
    decode_session_token,
)
from recherches_immo.domain.enums import Role
from recherches_immo.domain.models import User

DbSession = Annotated[Session, Depends(get_db)]


def _unauthorized(detail: str = "Authentification requise.") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def get_claims(
    ri_session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> SessionClaims:
    if not ri_session:
        raise _unauthorized()
    claims = decode_session_token(ri_session)
    if claims is None:
        raise _unauthorized("Session expirée.")
    return claims


Claims = Annotated[SessionClaims, Depends(get_claims)]


def _load_user(db: Session, claims: SessionClaims) -> User:
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.token_version:
        raise _unauthorized("Session expirée.")
    return user


def get_current_user(db: DbSession, claims: Claims) -> User:
    if claims.stage != SessionStage.FULL:
        raise _unauthorized("Double authentification requise.")
    return _load_user(db, claims)


def get_partial_user(db: DbSession, claims: Claims) -> tuple[User, SessionStage]:
    """Utilisateur à une étape intermédiaire de connexion (TOTP en attente ou à configurer)."""
    return _load_user(db, claims), claims.stage


CurrentUser = Annotated[User, Depends(get_current_user)]
PartialUser = Annotated[tuple[User, SessionStage], Depends(get_partial_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Réservé aux administrateurs."
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
