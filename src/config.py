"""
Configuration globale du pipeline
Charge les variables d'environnement de manière type-safe
"""

from pathlib import Path
from urllib.parse import quote

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

WEAK_PASSWORDS = {"", "changeme", "changez-moi", "postgres", "password", "admin"}


class Settings(BaseSettings):
    """Paramètres applicatifs du projet"""

    # Environnement d'exécution
    app_env: str = Field(default="dev", alias="APP_ENV")

    # Base de données PostgreSQL
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5436, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="distribplus", alias="POSTGRES_DB")
    postgres_user: str = Field(default="distribplus", alias="POSTGRES_USER")
    postgres_password: str = Field(default="changeme", alias="POSTGRES_PASSWORD")

    # Metabase
    metabase_url: str = Field(default="http://localhost:3000", alias="METABASE_URL")
    metabase_admin_email: str = Field(default="admin@bi.local", alias="METABASE_ADMIN_EMAIL")
    metabase_admin_password: str = Field(default="", alias="METABASE_ADMIN_PASSWORD")
    metabase_pg_host: str = Field(default="postgres", alias="METABASE_PG_HOST")
    metabase_pg_port: int = Field(default=5432, alias="METABASE_PG_INTERNAL_PORT")

    # Chemins des données
    data_inbox: Path = Field(default=Path("./data/inbox"), alias="DATA_INBOX")
    data_rejects: Path = Field(default=Path("./data/rejects"), alias="DATA_REJECTS")
    data_archive: Path = Field(default=Path("./data/archive"), alias="DATA_ARCHIVE")

    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @field_validator("app_env")
    @classmethod
    def _validate_app_env(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"dev", "test", "prod"}:
            raise ValueError("APP_ENV doit valoir dev, test ou prod")
        return value

    def _password_is_strong(self, value: str) -> bool:
        """Vérifie qu'un secret résiste aux mots de passe triviaux"""
        lowered = value.lower()
        return (
            len(value) >= 12
            and lowered not in WEAK_PASSWORDS
            and len(set(lowered)) >= 8
            and self.postgres_user.lower() not in lowered
            and self.postgres_db.lower() not in lowered
        )

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if self.app_env != "prod":
            return self

        if not self._password_is_strong(self.postgres_password):
            raise ValueError(
                "POSTGRES_PASSWORD doit être une valeur robuste d'au moins 12 caractères en prod"
            )
        if not self._password_is_strong(self.metabase_admin_password):
            raise ValueError(
                "METABASE_ADMIN_PASSWORD doit contenir au moins 12 caractères robustes en prod"
            )
        if self.postgres_password == self.metabase_admin_password:
            raise ValueError("POSTGRES_PASSWORD et METABASE_ADMIN_PASSWORD doivent être distincts")
        return self

    @property
    def database_url(self) -> str:
        """URL de connexion standard SQLAlchemy / Psycopg"""
        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password, safe="")
        return (
            f"postgresql://{user}:{password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
