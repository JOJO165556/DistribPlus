"""
Calcul de l'instantané quotidien de stock (dwh.fait_stock_jour)
et initialisation des vues analytiques KPI.
"""
from pathlib import Path
from typing import Any

from src.database import get_connection


def refresh_daily_stock() -> dict[str, Any]:
    """
    Calcule et met à jour dwh.fait_stock_jour à partir des mouvements de stock
    et des commandes B2B en attente (stock réservé).
    """
    sql_compute = """
        WITH bornes AS (
            SELECT MIN(t.date_jour) AS min_date, MAX(t.date_jour) AS max_date
            FROM dwh.fait_mouvement_stock m
            JOIN dwh.dim_temps t ON m.date_sk = t.date_sk
        ),
        calendrier AS (
            SELECT t.date_sk, t.date_jour
            FROM dwh.dim_temps t
            CROSS JOIN bornes b
            WHERE t.date_jour BETWEEN b.min_date AND b.max_date
        ),
        produits_actifs AS (
            SELECT DISTINCT produit_sk, produit_id
            FROM dwh.dim_produit
            WHERE est_courant = true
        ),
        entrepots AS (
            SELECT entrepot_sk FROM dwh.dim_entrepot
        ),
        grille_base AS (
            SELECT c.date_sk, c.date_jour, p.produit_sk, p.produit_id, e.entrepot_sk
            FROM calendrier c
            CROSS JOIN produits_actifs p
            CROSS JOIN entrepots e
        ),
        mouvements_jour AS (
            SELECT
                m.date_sk,
                dp.produit_id,
                m.entrepot_sk,
                SUM(
                    CASE
                        WHEN m.type_mvt = 'SORTIE' THEN -m.quantite
                        ELSE m.quantite
                    END
                ) AS delta_jour
            FROM dwh.fait_mouvement_stock m
            JOIN dwh.dim_produit dp ON m.produit_sk = dp.produit_sk
            GROUP BY m.date_sk, dp.produit_id, m.entrepot_sk
        ),
        physique_cumul AS (
            SELECT
                g.date_sk,
                g.date_jour,
                g.produit_sk,
                g.produit_id,
                g.entrepot_sk,
                GREATEST(
                    0,
                    SUM(COALESCE(mj.delta_jour, 0)) OVER (
                        PARTITION BY g.produit_id, g.entrepot_sk
                        ORDER BY g.date_sk
                    )::INT
                ) AS stock_physique
            FROM grille_base g
            LEFT JOIN mouvements_jour mj
              ON g.date_sk = mj.date_sk
             AND g.produit_id = mj.produit_id
             AND g.entrepot_sk = mj.entrepot_sk
        ),
        commandes_pending AS (
            SELECT DISTINCT ON (b.order_id, UPPER(TRIM(b.sku)))
                b.order_id,
                SUBSTRING(b.created_at FROM 1 FOR 10)::DATE AS order_date,
                re.entite_id AS produit_id,
                b.qty::NUMERIC::INT AS qty_reservee
            FROM staging.b2b_raw b
            JOIN ref.ref_externe re
              ON re.source = 'b2b'
             AND re.type_entite = 'PRODUIT'
             AND re.reference_externe = UPPER(TRIM(b.sku))
            WHERE UPPER(TRIM(b.status)) = 'PENDING'
              AND b.created_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
              AND SUBSTRING(b.created_at FROM 1 FOR 10)::DATE <= CURRENT_DATE
              AND b.qty ~ '^[0-9]+(\\.[0-9]+)?$'
              AND b.qty::NUMERIC > 0
              AND NOT EXISTS (
                  SELECT 1 FROM dwh.fait_mouvement_stock m
                  WHERE m.ref_document = b.order_id AND m.type_mvt = 'SORTIE'
              )
        ),
        reserve_jour AS (
            SELECT
                pc.date_sk,
                pc.produit_sk,
                pc.entrepot_sk,
                pc.stock_physique,
                COALESCE(SUM(cp.qty_reservee), 0)::INT AS stock_reserve
            FROM physique_cumul pc
            LEFT JOIN commandes_pending cp
              ON pc.produit_id = cp.produit_id
             AND pc.date_jour >= cp.order_date
            GROUP BY pc.date_sk, pc.produit_sk, pc.entrepot_sk, pc.stock_physique
        )
        INSERT INTO dwh.fait_stock_jour (
            date_sk, produit_sk, entrepot_sk, stock_physique, stock_reserve, stock_disponible
        )
        SELECT
            date_sk,
            produit_sk,
            entrepot_sk,
            stock_physique,
            stock_reserve,
            GREATEST(0, stock_physique - stock_reserve) AS stock_disponible
        FROM reserve_jour
        ON CONFLICT (date_sk, produit_sk, entrepot_sk)
        DO UPDATE SET
            stock_physique = EXCLUDED.stock_physique,
            stock_reserve = EXCLUDED.stock_reserve,
            stock_disponible = EXCLUDED.stock_disponible;
    """

    views_path = Path("infra/sql/init/06_kpi_views.sql")
    views_sql = views_path.read_text(encoding="utf-8") if views_path.exists() else ""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_compute)
            if views_sql:
                cur.execute(views_sql)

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


if __name__ == "__main__":
    summary = refresh_daily_stock()
    print("Calcul du stock quotidien et KPI stock terminé :")
    for k, v in summary.items():
        print(f"  * {k}: {v}")
