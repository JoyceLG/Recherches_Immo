"""Fabriques communes aux tests (base de données, client API authentifié)."""

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from recherches_immo.core.security import hash_password
from recherches_immo.domain.enums import Role, SourceKind
from recherches_immo.domain.models import Source, User

PASSWORD = "mot-de-passe-solide-42"
CSRF = {"X-Requested-With": "fetch"}


def make_user(
    db: Session, email: str = "admin@foyer.fr", role: Role = Role.ADMIN, totp: bool = True
) -> User:
    user = User(
        email=email,
        display_name=email.split("@")[0],
        role=role,
        password_hash=hash_password(PASSWORD),
        totp_secret=pyotp.random_base32() if totp else None,
        totp_enabled=totp,
    )
    db.add(user)
    db.commit()
    return user


def make_source(db: Session, code: str = "agence_test", **kwargs: object) -> Source:
    defaults: dict[str, object] = {
        "name": "Agence test",
        "kind": SourceKind.SCRAPER,
        "connector": "html_list",
        "enabled": True,
        "interval_minutes": 60,
        "config": {"start_urls": ["https://agence.example/r"], "item_selector": "li"},
    }
    defaults.update(kwargs)
    source = Source(code=code, **defaults)
    db.add(source)
    db.commit()
    return source


def login(client: TestClient, user: User) -> None:
    r = client.post(
        "/api/auth/login", json={"email": user.email, "password": PASSWORD}, headers=CSRF
    )
    assert r.status_code == 200, r.text
    assert r.json()["stage"] == "totp_pending"
    assert user.totp_secret
    code = pyotp.TOTP(user.totp_secret).now()
    r = client.post("/api/auth/totp/verify", json={"code": code}, headers=CSRF)
    assert r.status_code == 200, r.text
    assert r.json()["stage"] == "full"
