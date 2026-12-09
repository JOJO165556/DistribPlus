import pytest
from pydantic import ValidationError

from src.config import Settings


def test_production_rejects_weak_database_password() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="prod",
            postgres_password="changeme",
            metabase_admin_password="mot-de-passe-solide",
        )


def test_production_rejects_weak_metabase_password() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="prod",
            postgres_password="mot-de-passe-solide",
            metabase_admin_password="changeme",
        )


def test_production_accepts_strong_passwords() -> None:
    settings = Settings(
        app_env="prod",
        postgres_password="mot-de-passe-solide",
        metabase_admin_password="autre-mot-de-passe-solide",
    )
    assert settings.app_env == "prod"


def test_database_url_encodes_special_characters() -> None:
    settings = Settings(postgres_password="p@ss/word")
    assert "p%40ss%2Fword" in settings.database_url


def test_invalid_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="recette")
