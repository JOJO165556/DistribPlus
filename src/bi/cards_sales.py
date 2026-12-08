"""
Cartes du tableau de bord Ventes
"""

from __future__ import annotations

from src.bi.specs import CardSpec, TemplateTag

SALES_TAGS = (
    TemplateTag(name="periode", display_name="Période"),
    TemplateTag(name="canal", display_name="Canal"),
)

# Filtres appliqués aux requêtes sur la vue dwh.v_kpi_ventes
VUE_VENTES_FILTERS = """
    [[AND canal IN ({{canal}})]]
    [[AND CONCAT(annee, '-', LPAD(mois::text, 2, '0')) IN ({{periode}})]]
"""

# Filtres appliqués aux requêtes sur le fait de ventes et ses dimensions
FAIT_VENTES_FILTERS = """
    [[AND c.code IN ({{canal}})]]
    [[AND CONCAT(t.annee, '-', LPAD(t.mois::text, 2, '0')) IN ({{periode}})]]
"""

SALES_CARDS: tuple[CardSpec, ...] = (
    # Dashboard Ventes
    CardSpec(
        key="ca_total",
        name="Chiffre d'affaires HT total (XOF)",
        description="KPI-01 — CA HT sur la période et le canal sélectionnés.",
        sql=f"""
        SELECT ROUND(COALESCE(SUM(ca_ht), 0), 0) AS ca_ht_total
        FROM dwh.v_kpi_ventes
        WHERE 1 = 1
        {VUE_VENTES_FILTERS};
    """,
        display="scalar",
        template_tags=SALES_TAGS,
    ),
    CardSpec(
        key="marge_totale",
        name="Marge brute totale (XOF)",
        description="KPI-05 — marge brute sur la période et le canal sélectionnés.",
        sql=f"""
        SELECT ROUND(COALESCE(SUM(marge_brute), 0), 0) AS marge_totale
        FROM dwh.v_kpi_ventes
        WHERE 1 = 1
        {VUE_VENTES_FILTERS};
    """,
        display="scalar",
        template_tags=SALES_TAGS,
    ),
    CardSpec(
        key="taux_marge",
        name="Taux de marge global (%)",
        description="KPI-06 — marge brute / CA HT.",
        sql=f"""
        SELECT ROUND(
            COALESCE(
                (SUM(marge_brute) / NULLIF(SUM(ca_ht), 0)) * 100,
                0
            ),
            2
        ) AS taux_marge_pct
        FROM dwh.v_kpi_ventes
        WHERE 1 = 1
        {VUE_VENTES_FILTERS};
    """,
        display="scalar",
        template_tags=SALES_TAGS,
    ),
    CardSpec(
        key="panier_moyen",
        name="Panier moyen (XOF)",
        description="KPI-03 — CA HT / nombre de commandes distinctes.",
        sql=f"""
        SELECT ROUND(
            COALESCE(
                SUM(f.montant_ht) / NULLIF(COUNT(DISTINCT f.commande_id), 0),
                0
            ),
            0
        ) AS panier_moyen
        FROM dwh.fait_ventes f
        JOIN dwh.dim_temps t ON f.date_sk = t.date_sk
        JOIN dwh.dim_canal c ON f.canal_sk = c.canal_sk
        WHERE f.statut = 'VALIDE'
        {FAIT_VENTES_FILTERS};
    """,
        display="scalar",
        template_tags=SALES_TAGS,
    ),
    CardSpec(
        key="quantites_vendues",
        name="Quantités vendues",
        description="KPI-04 — quantités vendues sur la période et le canal.",
        sql=f"""
        SELECT COALESCE(SUM(quantites_vendues), 0) AS quantites_vendues
        FROM dwh.v_kpi_ventes
        WHERE 1 = 1
        {VUE_VENTES_FILTERS};
    """,
        display="scalar",
        template_tags=SALES_TAGS,
    ),
    CardSpec(
        key="ca_canal_mois",
        name="CA HT par mois et canal",
        description="KPI-01 et KPI-07 — évolution du CA par canal.",
        sql=f"""
        SELECT
            CONCAT(annee, '-', LPAD(mois::text, 2, '0')) AS periode,
            canal,
            SUM(ca_ht) AS ca_ht
        FROM dwh.v_kpi_ventes
        WHERE 1 = 1
        {VUE_VENTES_FILTERS}
        GROUP BY annee, mois, canal
        ORDER BY periode, canal;
    """,
        display="bar",
        template_tags=SALES_TAGS,
        visualization_settings={
            "graph.dimensions": ["periode", "canal"],
            "graph.metrics": ["ca_ht"],
        },
    ),
    CardSpec(
        key="ca_categorie",
        name="CA HT par catégorie de produit",
        description="KPI-01 — répartition du CA par catégorie.",
        sql=f"""
        SELECT
            categorie,
            SUM(ca_ht) AS ca_ht,
            SUM(marge_brute) AS marge_brute
        FROM dwh.v_kpi_ventes
        WHERE 1 = 1
        {VUE_VENTES_FILTERS}
        GROUP BY categorie
        ORDER BY ca_ht DESC;
    """,
        display="bar",
        template_tags=SALES_TAGS,
        visualization_settings={
            "graph.dimensions": ["categorie"],
            "graph.metrics": ["ca_ht"],
        },
    ),
    CardSpec(
        key="top_produits",
        name="Top 10 produits par CA HT",
        description="KPI-01 et KPI-05 — produits les plus rentables.",
        sql=f"""
        SELECT
            p.produit_id,
            p.libelle,
            p.categorie,
            SUM(f.quantite) AS quantites,
            ROUND(SUM(f.montant_ht), 0) AS ca_ht,
            ROUND(SUM(f.marge), 0) AS marge
        FROM dwh.fait_ventes f
        JOIN dwh.dim_produit p ON f.produit_sk = p.produit_sk
        JOIN dwh.dim_temps t ON f.date_sk = t.date_sk
        JOIN dwh.dim_canal c ON f.canal_sk = c.canal_sk
        WHERE f.statut = 'VALIDE'
        {FAIT_VENTES_FILTERS}
        GROUP BY p.produit_id, p.libelle, p.categorie
        ORDER BY ca_ht DESC
        LIMIT 10;
    """,
        display="table",
        template_tags=SALES_TAGS,
    ),
)
