"""
Maintenance de la base : application idempotente des index de performance
"""

from __future__ import annotations

from pathlib import Path

from src.database import get_connection

INDEX_FILE = (
    Path(__file__).resolve().parents[2] / "infra" / "sql" / "init" / "07_performance_indexes.sql"
)

ANALYZE_TABLES = (
    "dwh.dim_temps",
    "dwh.dim_canal",
    "dwh.dim_entrepot",
    "dwh.dim_produit",
    "dwh.dim_client",
    "dwh.fait_ventes",
    "dwh.fait_mouvement_stock",
    "dwh.fait_stock_jour",
    "staging.caisse_raw",
    "staging.b2b_raw",
    "staging.stock_raw",
    "ref.ref_externe",
)


def ensure_performance_indexes() -> dict[str, str]:
    """Applique les index analytiques et rafraîchit les statistiques du planificateur"""
    if not INDEX_FILE.exists():
        raise FileNotFoundError(f"Script d'index introuvable : {INDEX_FILE}")

    sql = INDEX_FILE.read_text(encoding="utf-8")
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"ANALYZE {', '.join(ANALYZE_TABLES)}")

    return {"statut": "applique", "fichier": INDEX_FILE.name}
