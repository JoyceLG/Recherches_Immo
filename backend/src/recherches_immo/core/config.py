"""Configuration de l'application, lue depuis les variables d'environnement (ou un fichier .env)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Général
    environment: Literal["production", "development", "test"] = "production"
    app_name: str = "Recherches Immobilières"
    public_url: str = "http://localhost:8000"
    log_level: str = "INFO"
    log_json: bool = True
    timezone: str = "Europe/Paris"

    # Base de données
    database_url: str = "postgresql+psycopg://immo:immo@db:5432/immo"

    # Sécurité
    secret_key: SecretStr = SecretStr("change-me")
    session_hours: int = 12
    cookie_secure: bool = True
    require_totp: bool = True
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    # Boîte mail recevant les alertes des portails (IMAP générique)
    imap_host: str | None = None
    imap_port: int = 993
    # true : IMAPS (port 993). false : IMAP simple, avec STARTTLS si le serveur le propose.
    imap_ssl: bool = True
    imap_user: str | None = None
    imap_password: SecretStr | None = None
    imap_folder: str = "INBOX"
    imap_lookback_days: int = 14
    imap_poll_minutes: int = 30

    # Collecte HTTP
    http_user_agent: str = "RecherchesImmo/0.1 (veille immobiliere personnelle)"
    http_timeout_s: float = 20.0
    source_max_failures: int = 5

    # Biens (lot 2) : géocodage à la commune et dédoublonnage
    # Département privilégié quand une annonce ne donne qu'un nom de commune ambigu.
    default_departement: str = "49"
    geocoding_enabled: bool = True
    # Télécharge la première photo de chaque annonce pour en calculer l'empreinte.
    photo_hash_enabled: bool = True

    # Appareils de confiance (2FA) : valeur par défaut, modifiable par l'administrateur.
    trusted_device_days: int = 30

    # Worker
    backup_dir: str = "/data/backups"
    backup_keep: int = 14
    backup_hour: int = 3

    # Front compilé servi par FastAPI
    static_dir: str = Field(default="/app/static")

    @property
    def is_dev(self) -> bool:
        return self.environment != "production"

    @property
    def imap_configured(self) -> bool:
        return bool(self.imap_host and self.imap_user and self.imap_password)


@lru_cache
def get_settings() -> Settings:
    return Settings()
