"""
Instantané quotidien de stock (dwh.fait_stock_jour) et synthèse KPI
Le calcul est assuré par le modèle dbt fait_stock_jour et la vue v_kpi_stock
"""

from __future__ import annotations

from typing import Any

from src.database import get_connection
from src.orchestration.dbt_runner import run_dbt

STOCK_MODELS = "+v_kpi_stock +v_kpi_ventes"


def build_stock_daily() -> dict[str, Any]:
    """Construit l'instantané de stock et les vues KPI via dbt"""
    return run_dbt(select=STOCK_MODELS)


def stock_quality_summary() -> dict[str, Any]:
    """Retourne la synthèse des indicateurs de stock à la dernière date"""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS total_lignes FROM dwh.fait_stock_jour;")
            total_lignes = cur.fetchone()["total_lignes"]

            cur.execute(
                """
                SELECT
                    COUNT(*) AS nb_produits,
                    SUM(CASE WHEN stock_disponible = 0 THEN 1 ELSE 0 END) AS nb_en_rupture,
                    SUM(CASE WHEN est_dormant THEN 1 ELSE 0 END) AS nb_dormants,
                    ROUND(AVG(couverture_jours), 1) AS couverture_moyenne_j,
                    ROUND(AVG(rotation_stock), 2) AS rotation_moyenne
                FROM dwh.v_kpi_stock;
                """
            )
            kpi_summary = cur.fetchone()

    return {
        "lignes_fait_stock_jour": total_lignes,
        **dict(kpi_summary),
    }


def refresh_daily_stock() -> dict[str, Any]:
    """Recalcule l'instantané quotidien puis retourne la synthèse KPI"""
    build_stock_daily()
    return stock_quality_summary()


if __name__ == "__main__":
    summary = refresh_daily_stock()
    print("Calcul du stock quotidien et KPI stock terminé :")
    for k, v in summary.items():
        print(f"  * {k}: {v}")
