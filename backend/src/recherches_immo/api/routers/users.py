from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from recherches_immo.api.deps import AdminUser, DbSession
from recherches_immo.core.security import hash_password
from recherches_immo.domain.enums import Role
from recherches_immo.domain.models import User
from recherches_immo.schemas.user import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(db: DbSession, _admin: AdminUser) -> list[User]:
    return list(db.scalars(select(User).order_by(User.display_name)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: DbSession, _admin: AdminUser) -> User:
    email = body.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette adresse est déjà utilisée.")
    user = User(
        email=email,
        display_name=body.display_name,
        role=body.role,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: DbSession, admin: AdminUser) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable.")
    if user.id == admin.id and (body.role == Role.MEMBER or body.is_active is False):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vous ne pouvez pas vous rétrograder.")
    if body.display_name is not None:
        user.display_name = body.display_name
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
        user.token_version += 1
    if body.password:
        user.password_hash = hash_password(body.password)
        user.token_version += 1
    if body.reset_totp:
        user.totp_enabled, user.totp_secret = False, None
        user.token_version += 1
    db.commit()
    return user
