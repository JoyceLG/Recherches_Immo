"""Commandes d'administration : recherches-immo <commande>"""

import argparse
import getpass
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from recherches_immo.core.db import session_scope
from recherches_immo.core.security import hash_password, validate_password_strength
from recherches_immo.domain.enums import Role
from recherches_immo.domain.models import User
from recherches_immo.services.seed import seed_sources


def _alembic_config() -> Config:
    here = Path(__file__).resolve()
    for base in (Path.cwd(), *here.parents):
        ini = base / "alembic.ini"
        if ini.is_file():
            cfg = Config(str(ini))
            cfg.set_main_option("script_location", str(base / "alembic"))
            return cfg
    raise SystemExit("alembic.ini introuvable")


def cmd_migrate(_args: argparse.Namespace) -> None:
    command.upgrade(_alembic_config(), "head")
    print("Base de données à jour.")


def cmd_seed(_args: argparse.Namespace) -> None:
    with session_scope() as session:
        created = seed_sources(session)
    print(f"{created} source(s) créée(s).")


def cmd_create_admin(args: argparse.Namespace) -> None:
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Mot de passe : ")
    try:
        validate_password_strength(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    email = args.email.lower()
    with session_scope() as session:
        user = session.scalar(select(User).where(func.lower(User.email) == email))
        if user is None:
            session.add(
                User(
                    email=email,
                    display_name=args.name,
                    role=Role.ADMIN,
                    password_hash=hash_password(password),
                )
            )
            print(f"Administrateur {email} créé.")
        else:
            user.password_hash = hash_password(password)
            user.role, user.is_active = Role.ADMIN, True
            user.token_version += 1
            if args.reset_totp:
                user.totp_enabled, user.totp_secret = False, None
            print(f"Administrateur {email} mis à jour.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="recherches-immo")
    sub = parser.add_subparsers(required=True)
    sub.add_parser("migrate", help="Appliquer les migrations").set_defaults(func=cmd_migrate)
    sub.add_parser("seed", help="Créer les sources initiales").set_defaults(func=cmd_seed)
    p = sub.add_parser("create-admin", help="Créer ou réinitialiser un administrateur")
    p.add_argument("--email", required=True)
    p.add_argument("--name", default="Admin")
    p.add_argument(
        "--reset-totp", action="store_true", help="Désactiver la 2FA (perte du téléphone)"
    )
    p.set_defaults(func=cmd_create_admin)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main(sys.argv[1:])
