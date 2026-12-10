import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from recherches_immo.api.app import create_app
from recherches_immo.core.config import get_settings
from recherches_immo.domain.enums import Role
from recherches_immo.domain.models import User
from tests.helpers import CSRF, PASSWORD, login, make_user


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def _login(
    client: TestClient, email: str, password: str = PASSWORD
) -> tuple[int, dict[str, object]]:
    r = client.post("/api/auth/login", json={"email": email, "password": password}, headers=CSRF)
    return r.status_code, r.json()


def test_health_and_security_headers(client: TestClient, db: Session) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"


def test_protected_routes_require_login(client: TestClient, db: Session) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/sources").status_code == 401


def test_csrf_header_required_for_mutations(client: TestClient, db: Session) -> None:
    user = make_user(db)
    r = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert r.status_code == 403


def test_full_login_with_totp(client: TestClient, db: Session) -> None:
    user = make_user(db)
    status, body = _login(client, user.email.upper())  # e-mail insensible à la casse
    assert (status, body["stage"]) == (200, "totp_pending")
    # Mot de passe validé mais pas encore le code : pas d'accès.
    assert client.get("/api/auth/me").status_code == 401

    r = client.post("/api/auth/totp/verify", json={"code": "000000"}, headers=CSRF)
    assert r.status_code == 401
    assert user.totp_secret
    r = client.post(
        "/api/auth/totp/verify", json={"code": pyotp.TOTP(user.totp_secret).now()}, headers=CSRF
    )
    assert r.status_code == 200 and r.json()["stage"] == "full"
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["email"] == user.email

    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie

    assert client.post("/api/auth/logout", headers=CSRF).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_first_login_requires_totp_enrollment(client: TestClient, db: Session) -> None:
    user = make_user(db, totp=False)
    _status, body = _login(client, user.email)
    assert body["stage"] == "totp_enroll"
    assert client.get("/api/sources").status_code == 401

    setup = client.post("/api/auth/totp/setup", headers=CSRF)
    assert setup.status_code == 200
    data = setup.json()
    assert data["otpauth_uri"].startswith("otpauth://totp/")
    assert data["qr_svg"].startswith("<svg")

    bad = client.post("/api/auth/totp/enable", json={"code": "123456"}, headers=CSRF)
    assert bad.status_code == 401
    code = pyotp.TOTP(data["secret"]).now()
    r = client.post("/api/auth/totp/enable", json={"code": code}, headers=CSRF)
    assert r.status_code == 200 and r.json()["stage"] == "full"
    assert client.get("/api/auth/me").json()["totp_enabled"] is True

    db.refresh(user)
    assert user.totp_enabled
    # Une fois activée, la 2FA ne peut pas être reconfigurée sans réinitialisation par un admin.
    assert client.post("/api/auth/totp/setup", headers=CSRF).status_code == 400


def test_login_without_totp_when_disabled(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "require_totp", False)
    user = make_user(db, totp=False)
    assert _login(client, user.email)[1]["stage"] == "full"


def test_bad_password_and_lockout(client: TestClient, db: Session) -> None:
    user = make_user(db)
    for _ in range(get_settings().login_max_failures):
        status, body = _login(client, user.email, "mauvais-mot-de-passe")
        assert status == 401 and body["detail"] == "Identifiants invalides."
    # Même le bon mot de passe est refusé pendant le verrouillage.
    assert _login(client, user.email)[0] == 429


def test_unknown_and_inactive_users(client: TestClient, db: Session) -> None:
    assert _login(client, "inconnu@foyer.fr")[0] == 401
    user = make_user(db)
    user.is_active = False
    db.commit()
    assert _login(client, user.email)[0] == 401


def test_password_change_invalidates_other_sessions(client: TestClient, db: Session) -> None:
    user = make_user(db)
    other = TestClient(create_app())
    login(client, user)
    login(other, user)
    r = client.post(
        "/api/auth/password",
        json={"current_password": PASSWORD, "new_password": "un-nouveau-mot-de-passe"},
        headers=CSRF,
    )
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401


def test_users_admin_only(client: TestClient, db: Session) -> None:
    admin = make_user(db)
    member = make_user(db, "membre@foyer.fr", Role.MEMBER)
    login(client, member)
    assert client.get("/api/users").status_code == 403

    admin_client = TestClient(create_app())
    login(admin_client, admin)
    r = admin_client.post(
        "/api/users",
        json={"email": "Nouveau@Foyer.fr", "display_name": "Nouveau", "password": "x" * 12},
        headers=CSRF,
    )
    assert r.status_code == 201 and r.json()["email"] == "nouveau@foyer.fr"
    dup = admin_client.post(
        "/api/users",
        json={"email": "nouveau@foyer.fr", "display_name": "N", "password": "x" * 12},
        headers=CSRF,
    )
    assert dup.status_code == 409
    short = admin_client.post(
        "/api/users",
        json={"email": "a@b.fr", "display_name": "A", "password": "court"},
        headers=CSRF,
    )
    assert short.status_code == 422

    # Réinitialiser la 2FA d'un membre le déconnecte.
    r = admin_client.patch(f"/api/users/{member.id}", json={"reset_totp": True}, headers=CSRF)
    assert r.status_code == 200 and r.json()["totp_enabled"] is False
    assert client.get("/api/auth/me").status_code == 401

    # Un admin ne peut pas se rétrograder lui-même.
    r = admin_client.patch(f"/api/users/{admin.id}", json={"role": "member"}, headers=CSRF)
    assert r.status_code == 400
    assert len(admin_client.get("/api/users").json()) == 3
    assert isinstance(db.get(User, admin.id), User)
