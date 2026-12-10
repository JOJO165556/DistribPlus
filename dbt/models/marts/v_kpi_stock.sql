{{ config(materialized='view') }}

with derniere_date as (
    select
        max(s.date_sk) as max_date_sk,
        max(t.date_jour) as max_date
    from {{ ref('fait_stock_jour') }} s
    join {{ source('dwh', 'dim_temps') }} t on s.date_sk = t.date_sk
),

stock_courant as (
    select
        s.produit_sk,
        s.entrepot_sk,
        s.stock_physique,
        s.stock_reserve,
        s.stock_disponible
    from {{ ref('fait_stock_jour') }} s
    cross join derniere_date d
    where s.date_sk = d.max_date_sk
),

stats_stock as (
    select
        s.produit_sk,
        s.entrepot_sk,
        count(*) as nb_jours_suivis,
        sum(case when s.stock_disponible = 0 then 1 else 0 end) as jours_rupture,
        avg(s.stock_physique) as stock_moyen
    from {{ ref('fait_stock_jour') }} s
    group by s.produit_sk, s.entrepot_sk
),

profondeur as (
    select least(30, (max(t.date_jour) - min(t.date_jour) + 1)) as nb_jours
    from {{ ref('fait_stock_jour') }} s
    join {{ source('dwh', 'dim_temps') }} t on s.date_sk = t.date_sk
),

ventes_30j as (
    select
        p.produit_id,
        sum(f.quantite) / greatest(pr.nb_jours, 1) as ventes_moy_jour_30j
    from {{ ref('stg_ventes') }} f
    join {{ source('dwh', 'dim_produit') }} p on f.produit_sk = p.produit_sk
    join {{ source('dwh', 'dim_temps') }} t on f.date_sk = t.date_sk
    cross join derniere_date d
    cross join profondeur pr
    where f.statut = 'VALIDE'
      and t.date_jour > (d.max_date - interval '30 days')
      and t.date_jour <= d.max_date
    group by p.produit_id, pr.nb_jours
),

ventes_globales as (
    select
        p.produit_id,
        sum(f.quantite * f.cout_unitaire) as cmv_total,
        max(t.date_jour) as derniere_vente
    from {{ ref('stg_ventes') }} f
    join {{ source('dwh', 'dim_produit') }} p on f.produit_sk = p.produit_sk
    join {{ source('dwh', 'dim_temps') }} t on f.date_sk = t.date_sk
    where f.statut = 'VALIDE'
    group by p.produit_id
)

select
    p.produit_id,
    p.libelle,
    p.categorie,
    e.entrepot_id,
    sc.stock_physique,
    sc.stock_reserve,
    sc.stock_disponible,
    round(coalesce(v30.ventes_moy_jour_30j, 0), 2) as ventes_moy_30j,
    round(
        case
            when coalesce(v30.ventes_moy_jour_30j, 0) > 0
                then sc.stock_disponible / v30.ventes_moy_jour_30j
            else null
        end,
        1
    ) as couverture_jours,
    round(
        case
            when (ss.stock_moyen * p.cout_standard) > 0
                then coalesce(vg.cmv_total, 0) * 365.0
                    / (nullif(ss.nb_jours_suivis, 0) * ss.stock_moyen * p.cout_standard)
            else 0
        end,
        2
    ) as rotation_stock,
    ss.jours_rupture,
    round((ss.jours_rupture::numeric / nullif(ss.nb_jours_suivis, 0)) * 100, 2) as taux_rupture_pct,
    coalesce(greatest(0, d.max_date - vg.derniere_vente), 999) as jours_sans_vente,
    (
        sc.stock_physique > 0
        and coalesce(greatest(0, d.max_date - vg.derniere_vente), 999)
            >= {{ var('dormant_days', 90) }}
    ) as est_dormant
from stock_courant sc
join {{ ref('ref_produits') }} p on sc.produit_sk = p.produit_sk
join {{ source('dwh', 'dim_entrepot') }} e on sc.entrepot_sk = e.entrepot_sk
join stats_stock ss
  on sc.produit_sk = ss.produit_sk
 and sc.entrepot_sk = ss.entrepot_sk
cross join derniere_date d
left join ventes_30j v30 on p.produit_id = v30.produit_id
left join ventes_globales vg on p.produit_id = vg.produit_id
