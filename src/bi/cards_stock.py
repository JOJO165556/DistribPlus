"""
Cartes du tableau de bord Stock
"""

from __future__ import annotations

from src.bi.specs import CardSpec

STOCK_CARDS: tuple[CardSpec, ...] = (
    # Dashboard Stock
    CardSpec(
        key="stock_ruptures",
        name="Produits en rupture de stock",
        description="KPI-08 — produits dont le stock disponible est nul.",
        sql="""
        SELECT COUNT(*) AS nb_ruptures
        FROM dwh.v_kpi_stock
        WHERE stock_disponible = 0;
    """,
        display="scalar",
    ),
    CardSpec(
        key="stock_alertes_couverture",
        name="Produits en alerte de couverture (< 10 jours)",
        description="KPI-09 — ruptures et couvertures inférieures à 10 jours.",
        sql="""
        SELECT COUNT(*) AS nb_alertes
        FROM dwh.v_kpi_stock
        WHERE stock_disponible = 0 OR couverture_jours < 10;
    """,
        display="scalar",
    ),
    CardSpec(
        key="stock_couverture_moy",
        name="Couverture moyenne (jours)",
        description="KPI-09 — couverture moyenne des produits en stock.",
        sql="""
        SELECT ROUND(AVG(couverture_jours), 1) AS couverture_moy_j
        FROM dwh.v_kpi_stock;
    """,
        display="scalar",
    ),
    CardSpec(
        key="stock_rotation_moy",
        name="Rotation moyenne du stock",
        description="KPI-10 — rotation moyenne du stock.",
        sql="""
        SELECT ROUND(AVG(rotation_stock), 2) AS rotation_moyenne
        FROM dwh.v_kpi_stock;
    """,
        display="scalar",
    ),
    CardSpec(
        key="stock_valeur",
        name="Valeur du stock (XOF)",
        description="Valorisation au coût standard des produits en stock.",
        sql="""
        SELECT ROUND(SUM(s.stock_physique * p.cout_standard), 0) AS valeur_stock
        FROM dwh.v_kpi_stock s
        JOIN dwh.dim_produit p
          ON p.produit_id = s.produit_id
         AND p.est_courant = true;
    """,
        display="scalar",
    ),
    CardSpec(
        key="stock_categorie",
        name="Stock disponible et réservé par catégorie",
        description="KPI-08 — stock physique, réservé et disponible par catégorie.",
        sql="""
        SELECT
            categorie,
            SUM(stock_physique) AS stock_physique,
            SUM(stock_reserve) AS stock_reserve,
            SUM(stock_disponible) AS stock_disponible
        FROM dwh.v_kpi_stock
        GROUP BY categorie
        ORDER BY stock_disponible DESC;
    """,
        display="bar",
        visualization_settings={
            "graph.dimensions": ["categorie"],
            "graph.metrics": ["stock_disponible", "stock_reserve"],
        },
    ),
    CardSpec(
        key="stock_alertes",
        name="Alertes rupture et faible couverture (< 10 jours)",
        description="KPI-09 — produits à surveiller en priorité.",
        sql="""
        SELECT
            produit_id,
            libelle,
            categorie,
            stock_physique,
            stock_reserve,
            stock_disponible,
            couverture_jours,
            taux_rupture_pct
        FROM dwh.v_kpi_stock
        WHERE stock_disponible = 0 OR couverture_jours < 10
        ORDER BY stock_disponible ASC, couverture_jours ASC NULLS FIRST
        LIMIT 25;
    """,
        display="table",
    ),
    CardSpec(
        key="stock_dormants",
        name="Produits dormants (90 jours sans vente)",
        description="KPI-12 — stock supérieur à zéro sans vente depuis 90 jours.",
        sql="""
        SELECT
            produit_id,
            libelle,
            categorie,
            stock_physique,
            stock_disponible,
            jours_sans_vente
        FROM dwh.v_kpi_stock
        WHERE stock_physique > 0
          AND jours_sans_vente >= 90
        ORDER BY jours_sans_vente DESC, stock_physique DESC
        LIMIT 25;
    """,
        display="table",
    ),
)
