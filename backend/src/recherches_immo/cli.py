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


def schema_is_current() -> bool:
    """Vrai si la base est à la dernière migration Alembic."""
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    from recherches_immo.core.db import get_engine

    heads = set(ScriptDirectory.from_config(_alembic_config()).get_heads())
    with get_engine().connect() as conn:
        current = set(MigrationContext.configure(conn).get_current_heads())
    return current == heads


def cmd_wait_schema(args: argparse.Namespace) -> None:
    """Attend que le conteneur web ait appliqué les migrations (démarrage du worker)."""
    import time

    for _ in range(max(1, args.timeout // 2)):
        if schema_is_current():
            print("Schéma de la base à jour.")
            return
        print("En attente des migrations (appliquées par le conteneur web)…", flush=True)
        time.sleep(2)
    raise SystemExit("Les migrations n'ont pas été appliquées à temps.")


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


def cmd_check_imap(_args: argparse.Namespace) -> None:
    """Vérifie l'accès à la boîte des alertes et compte les e-mails reconnus par source."""
    from datetime import UTC, datetime, timedelta

    from recherches_immo.connectors.base import ConnectorError
    from recherches_immo.connectors.email_alerts.connector import mailbox_from_settings
    from recherches_immo.connectors.email_alerts.imap_client import ImapMailbox
    from recherches_immo.core.config import get_settings
    from recherches_immo.domain.enums import SourceKind
    from recherches_immo.domain.models import Source

    settings = get_settings()
    try:
        mailbox = mailbox_from_settings(settings)
        assert isinstance(mailbox, ImapMailbox)
        since = (datetime.now(UTC) - timedelta(days=settings.imap_lookback_days)).date()
        senders = mailbox.senders_since(since)
    except ConnectorError as exc:
        raise SystemExit(f"ÉCHEC : {exc}") from exc
    print(
        f"Connexion IMAP OK ({settings.imap_user} @ {settings.imap_host}, "
        f"dossier {settings.imap_folder})."
    )
    print(f"{len(senders)} e-mail(s) reçu(s) depuis le {since:%d/%m/%Y}.")
    with session_scope() as session:
        sources = session.scalars(
            select(Source).where(Source.kind == SourceKind.EMAIL_ALERT).order_by(Source.name)
        ).all()
        for source in sources:
            filters = [f.lower() for f in source.config.get("sender_filters", [])]
            count = sum(1 for s in senders if any(f in s for f in filters))
            state = "active" if source.enabled else "inactive"
            print(f"  - {source.name} ({state}) : {count} e-mail(s)")
        known = [f.lower() for src in sources for f in src.config.get("sender_filters", [])]
    unknown = sorted({s for s in senders if not any(f in s for f in known)})
    if unknown:
        print("Expéditeurs non rattachés à une source : " + ", ".join(unknown[:10]))


def cmd_reread_emails(args: argparse.Namespace) -> None:
    """Relit les e-mails d'une source (après une correction de parser) : ils sont oubliés du
    journal et une collecte est demandée au worker. Les annonces déjà connues sont mises à
    jour sur place (même identifiant), sans doublon. Seuls les e-mails encore dans la fenêtre
    IMAP_LOOKBACK_DAYS sont concernés."""
    from sqlalchemy import delete

    from recherches_immo.domain.enums import SourceKind
    from recherches_immo.domain.models import JobRequest, ProcessedEmail, Source
    from recherches_immo.services.collect import JOB_COLLECT

    with session_scope() as session:
        source = session.scalar(select(Source).where(Source.code == args.source))
        if source is None or source.kind != SourceKind.EMAIL_ALERT:
            codes = session.scalars(
                select(Source.code).where(Source.kind == SourceKind.EMAIL_ALERT)
            ).all()
            raise SystemExit(
                f"Source e-mail inconnue : {args.source}. Sources : {', '.join(sorted(codes))}"
            )
        result = session.execute(
            delete(ProcessedEmail).where(ProcessedEmail.source_id == source.id)
        )
        session.add(JobRequest(job=JOB_COLLECT, source_id=source.id))
        count = getattr(result, "rowcount", 0) or 0
        print(
            f"{count} e-mail(s) de « {source.name} » seront relus : collecte demandée, "
            "elle démarre dans la minute (voir le Journal)."
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="recherches-immo")
    sub = parser.add_subparsers(required=True)
    sub.add_parser("migrate", help="Appliquer les migrations").set_defaults(func=cmd_migrate)
    sub.add_parser("seed", help="Créer les sources initiales").set_defaults(func=cmd_seed)
    w = sub.add_parser("wait-schema", help="Attendre que la base soit migrée")
    w.add_argument("--timeout", type=int, default=300, help="secondes")
    w.set_defaults(func=cmd_wait_schema)
    sub.add_parser(
        "check-imap", help="Tester l'accès à la boîte des alertes (lecture seule)"
    ).set_defaults(func=cmd_check_imap)
    r = sub.add_parser(
        "reread-emails", help="Relire les e-mails d'une source (après correction d'un parser)"
    )
    r.add_argument("--source", required=True, help="code de la source, ex. email_seloger")
    r.set_defaults(func=cmd_reread_emails)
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
