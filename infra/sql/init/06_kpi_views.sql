-- ==============================================================================
-- 06_kpi_views.sql
-- Vues analytiques des indicateurs ventes et stock pour la restitution
-- ==============================================================================

-- Vue KPI Ventes (KPI-01 à KPI-07)
CREATE OR REPLACE VIEW dwh.v_kpi_ventes AS
SELECT
    t.annee,
    t.mois,
    TRIM(t.mois_nom) AS mois_nom,
    c.code AS canal,
    p.categorie,
    COUNT(DISTINCT f.commande_id) AS nb_commandes,
    COUNT(*) AS nb_lignes,
    SUM(f.quantite) AS quantites_vendues,
    ROUND(SUM(f.montant_ht), 2) AS ca_ht,
    ROUND(SUM(f.marge), 2) AS marge_brute,
    ROUND(
        CASE WHEN SUM(f.montant_ht) > 0
             THEN (SUM(f.marge) / SUM(f.montant_ht)) * 100
             ELSE 0
        END, 2
    ) AS taux_marge_pct,
    ROUND(
        CASE WHEN COUNT(DISTINCT f.commande_id) > 0
             THEN SUM(f.montant_ht) / COUNT(DISTINCT f.commande_id)
             ELSE 0
        END, 2
    ) AS panier_moyen
FROM dwh.fait_ventes f
JOIN dwh.dim_temps t ON f.date_sk = t.date_sk
JOIN dwh.dim_canal c ON f.canal_sk = c.canal_sk
JOIN dwh.dim_produit p ON f.produit_sk = p.produit_sk
WHERE f.statut = 'VALIDE'
GROUP BY t.annee, t.mois, TRIM(t.mois_nom), c.code, p.categorie;

-- Vue KPI Stock (KPI-08 à KPI-12) à la dernière date disponible
CREATE OR REPLACE VIEW dwh.v_kpi_stock AS
WITH derniere_date AS (
    SELECT MAX(s.date_sk) AS max_date_sk, MAX(t.date_jour) AS max_date
    FROM dwh.fait_stock_jour s
    JOIN dwh.dim_temps t ON s.date_sk = t.date_sk
),
stock_courant AS (
    SELECT
        s.produit_sk,
        s.entrepot_sk,
        s.stock_physique,
        s.stock_reserve,
        s.stock_disponible
    FROM dwh.fait_stock_jour s
    CROSS JOIN derniere_date d
    WHERE s.date_sk = d.max_date_sk
),
stats_stock AS (
    SELECT
        s.produit_sk,
        s.entrepot_sk,
        COUNT(*) AS nb_jours_suivis,
        SUM(CASE WHEN s.stock_disponible = 0 THEN 1 ELSE 0 END) AS jours_rupture,
        AVG(s.stock_physique) AS stock_moyen
    FROM dwh.fait_stock_jour s
    GROUP BY s.produit_sk, s.entrepot_sk
),
ventes_30j AS (
    SELECT
        p.produit_id,
        SUM(f.quantite) / 30.0 AS ventes_moy_jour_30j
    FROM dwh.fait_ventes f
    JOIN dwh.dim_produit p ON f.produit_sk = p.produit_sk
    JOIN dwh.dim_temps t ON f.date_sk = t.date_sk
    CROSS JOIN derniere_date d
    WHERE f.statut = 'VALIDE'
      AND t.date_jour > (d.max_date - INTERVAL '30 days')
      AND t.date_jour <= d.max_date
    GROUP BY p.produit_id
),
ventes_globales AS (
    SELECT
        p.produit_id,
        SUM(f.quantite * f.cout_unitaire) AS cmv_total,
        MAX(t.date_jour) AS derniere_vente
    FROM dwh.fait_ventes f
    JOIN dwh.dim_produit p ON f.produit_sk = p.produit_sk
    JOIN dwh.dim_temps t ON f.date_sk = t.date_sk
    WHERE f.statut = 'VALIDE'
    GROUP BY p.produit_id
)
SELECT
    p.produit_id,
    p.libelle,
    p.categorie,
    e.entrepot_id,
    sc.stock_physique,
    sc.stock_reserve,
    sc.stock_disponible,
    ROUND(COALESCE(v30.ventes_moy_jour_30j, 0), 2) AS ventes_moy_30j,
    ROUND(
        CASE WHEN COALESCE(v30.ventes_moy_jour_30j, 0) > 0
             THEN sc.stock_disponible / v30.ventes_moy_jour_30j
             ELSE NULL
        END, 1
    ) AS couverture_jours,
    ROUND(
        CASE WHEN (ss.stock_moyen * p.cout_standard) > 0
             THEN COALESCE(vg.cmv_total, 0) / (ss.stock_moyen * p.cout_standard)
             ELSE 0
        END, 2
    ) AS rotation_stock,
    ss.jours_rupture,
    ROUND((ss.jours_rupture::numeric / NULLIF(ss.nb_jours_suivis, 0)) * 100, 2) AS taux_rupture_pct,
    COALESCE((d.max_date - vg.derniere_vente), 999) AS jours_sans_vente,
    (sc.stock_physique > 0 AND COALESCE((d.max_date - vg.derniere_vente), 999) >= 90) AS est_dormant
FROM stock_courant sc
JOIN dwh.dim_produit p ON sc.produit_sk = p.produit_sk
JOIN dwh.dim_entrepot e ON sc.entrepot_sk = e.entrepot_sk
JOIN stats_stock ss ON sc.produit_sk = ss.produit_sk AND sc.entrepot_sk = ss.entrepot_sk
CROSS JOIN derniere_date d
LEFT JOIN ventes_30j v30 ON p.produit_id = v30.produit_id
LEFT JOIN ventes_globales vg ON p.produit_id = vg.produit_id;
