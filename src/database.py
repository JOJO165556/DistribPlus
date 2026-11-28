"""
Gestionnaire des connexions à la base de données PostgreSQL.
Fournit un gestionnaire de contexte sécurisé avec gestion des transactions.
"""
from collections.abc import Generator
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row

from src.config import settings


@contextmanager
def get_connection(row_factory=dict_row) -> Generator[psycopg.Connection, None, None]:
    """
    Ouvre une connexion à la base de données avec gestion de transaction.
    Valide les changements en fin de bloc et annule en cas d'exception.
    """
    conn = psycopg.connect(
        settings.database_url,
        row_factory=row_factory,
    )
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
