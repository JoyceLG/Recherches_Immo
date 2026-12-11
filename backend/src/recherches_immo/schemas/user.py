from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from recherches_immo.domain.enums import Role
from recherches_immo.schemas.common import ORMModel


class UserOut(ORMModel):
    id: int
    email: str
    display_name: str
    role: Role
    is_active: bool
    totp_enabled: bool
    last_login_at: datetime | None
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    role: Role = Role.MEMBER


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=256)
    reset_totp: bool = False


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=256)


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class AuthState(BaseModel):
    """Réponse des étapes de connexion : indique au front l'écran suivant."""

    stage: str
    user: UserOut | None = None


class TotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str
