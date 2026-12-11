"""Paramètres de l'application modifiables par l'administrateur."""

from fastapi import APIRouter

from recherches_immo.api.deps import AdminUser, DbSession
from recherches_immo.schemas.user import SecuritySettings
from recherches_immo.services import devices

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/security", response_model=SecuritySettings)
def get_security(db: DbSession, _admin: AdminUser) -> SecuritySettings:
    return SecuritySettings(trusted_device_days=devices.trusted_device_days(db))


@router.put("/security", response_model=SecuritySettings)
def put_security(body: SecuritySettings, db: DbSession, _admin: AdminUser) -> SecuritySettings:
    devices.set_trusted_device_days(db, body.trusted_device_days)
    db.commit()
    return body
