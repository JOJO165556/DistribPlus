import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError

from src.config import Settings

STRONG_PASSWORD = "mot-de-passe-solide"
OTHER_STRONG_PASSWORD = "autre-mot-de-passe-solide"


def test_production_rejects_weak_database_password() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="prod",
            postgres_password="changeme",
            metabase_admin_password=OTHER_STRONG_PASSWORD,
        )


def test_production_rejects_weak_metabase_password() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="prod",
            postgres_password=STRONG_PASSWORD,
            metabase_admin_password="changeme",
        )


def test_production_rejects_short_password_not_in_weak_list() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="prod",
            postgres_password="abc12345",
            metabase_admin_password=OTHER_STRONG_PASSWORD,
        )


def test_production_rejects_shared_passwords() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="prod",
            postgres_password=STRONG_PASSWORD,
            metabase_admin_password=STRONG_PASSWORD,
        )


def test_production_rejects_password_containing_user_or_database() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="prod",
            postgres_user="distribplus",
            postgres_password="distribplus-2026",
            metabase_admin_password=OTHER_STRONG_PASSWORD,
        )


def test_production_accepts_strong_passwords() -> None:
    settings = Settings(
        _env_file=None,
        app_env="prod",
        postgres_password=STRONG_PASSWORD,
        metabase_admin_password=OTHER_STRONG_PASSWORD,
    )
    assert settings.app_env == "prod"


def test_production_environment_is_case_insensitive() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="PROD",
            postgres_password="changeme",
            metabase_admin_password=OTHER_STRONG_PASSWORD,
        )

    settings = Settings(
        _env_file=None,
        app_env="PROD",
        postgres_password=STRONG_PASSWORD,
        metabase_admin_password=OTHER_STRONG_PASSWORD,
    )
    assert settings.app_env == "prod"


def test_database_url_round_trips_credentials() -> None:
    settings = Settings(
        _env_file=None,
        postgres_user="app user",
        postgres_password="correct horse battery staple",
    )

    info = conninfo_to_dict(settings.database_url)

    assert info["user"] == "app user"
    assert info["password"] == "correct horse battery staple"


def test_invalid_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="recette")
