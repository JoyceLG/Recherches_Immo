from datetime import date

import pytest
from sqlalchemy.orm import Session

from recherches_immo import cli
from recherches_immo.services.seed import seed_sources


class FakeMailbox:
    def senders_since(self, since: date) -> list[str]:
        return ["leboncoin <noreply@mail.leboncoin.fr>", "news <promo@inconnu.fr>"]


def test_check_imap_report(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from recherches_immo.connectors.email_alerts import connector, imap_client

    seed_sources(db)
    db.commit()
    monkeypatch.setattr(imap_client, "ImapMailbox", FakeMailbox)
    monkeypatch.setattr(connector, "mailbox_from_settings", lambda _s: FakeMailbox())
    cli.main(["check-imap"])
    out = capsys.readouterr().out
    assert "Connexion IMAP OK" in out
    assert "2 e-mail(s) reçu(s)" in out
    assert "Leboncoin (alertes e-mail) (inactive) : 1 e-mail(s)" in out
    assert "SeLoger (alertes e-mail) (inactive) : 0 e-mail(s)" in out
    assert "promo@inconnu.fr" in out


def test_check_imap_without_configuration(db: Session) -> None:
    with pytest.raises(SystemExit, match="Boîte mail non configurée"):
        cli.main(["check-imap"])


def test_create_admin(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import select

    from recherches_immo.domain.models import User

    monkeypatch.setenv("ADMIN_PASSWORD", "court")
    with pytest.raises(SystemExit, match="12 caractères"):
        cli.main(["create-admin", "--email", "a@foyer.fr"])
    monkeypatch.setenv("ADMIN_PASSWORD", "un-mot-de-passe-long")
    cli.main(["create-admin", "--email", "A@Foyer.fr", "--name", "Admin"])
    cli.main(["create-admin", "--email", "a@foyer.fr", "--reset-totp"])
    db.expire_all()
    user = db.scalars(select(User)).one()
    assert user.email == "a@foyer.fr" and user.token_version == 1


def test_wait_schema(db: Session, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.schema_is_current()
    cli.main(["wait-schema", "--timeout", "2"])
    assert "à jour" in capsys.readouterr().out


def test_reread_emails(db: Session, capsys: pytest.CaptureFixture[str]) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import func, select

    from recherches_immo.connectors.base import ProcessedMessage
    from recherches_immo.domain.models import JobRequest, ProcessedEmail, Source
    from recherches_immo.pipeline.ingest import record_messages

    seed_sources(db)
    db.commit()
    seloger = db.scalars(select(Source).where(Source.code == "email_seloger")).one()
    lbc = db.scalars(select(Source).where(Source.code == "email_leboncoin")).one()
    now = datetime.now(UTC)
    record_messages(db, seloger.id, [ProcessedMessage("<s@x>", "a@seloger.com", "A", now, 1)])
    record_messages(db, lbc.id, [ProcessedMessage("<l@x>", "a@leboncoin.fr", "B", now, 2)])
    db.commit()

    cli.main(["reread-emails", "--source", "email_seloger"])
    assert "1 e-mail(s) de « SeLoger (alertes e-mail) » seront relus" in capsys.readouterr().out
    db.expire_all()
    assert db.scalars(select(ProcessedEmail.message_id)).all() == ["<l@x>"]
    assert db.scalar(select(func.count()).select_from(JobRequest)) == 1

    with pytest.raises(SystemExit, match="Source e-mail inconnue"):
        cli.main(["reread-emails", "--source", "inconnue"])
