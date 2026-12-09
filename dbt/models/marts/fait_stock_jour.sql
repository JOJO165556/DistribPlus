{{ config(
    materialized='incremental',
    unique_key=['date_sk', 'produit_sk', 'entrepot_sk'],
    on_schema_change='sync_all_columns',
    post_hook="analyze {{ this }}"
) }}

with bornes as (
    select
        min(t.date_jour) as date_min,
        max(t.date_jour) as date_max
    from {{ ref('stg_mouvements_stock') }} m
    join {{ source('dwh', 'dim_temps') }} t on m.date_sk = t.date_sk
),

calendrier as (
    select t.date_sk, t.date_jour
    from {{ source('dwh', 'dim_temps') }} t
    cross join bornes b
    where t.date_jour between b.date_min and b.date_max
),

produits_actifs as (
    select produit_sk, produit_id
    from {{ source('dwh', 'dim_produit') }}
    where est_courant
),

entrepots as (
    select entrepot_sk from {{ source('dwh', 'dim_entrepot') }}
),

grille_base as (
    select
        c.date_sk,
        c.date_jour,
        p.produit_sk,
        p.produit_id,
        e.entrepot_sk
    from calendrier c
    cross join produits_actifs p
    cross join entrepots e
),

mouvements_jour as (
    select
        m.date_sk,
        dp.produit_id,
        m.entrepot_sk,
        sum(
            case when m.type_mvt = 'SORTIE' then -m.quantite else m.quantite end
        ) as delta_jour
    from {{ ref('stg_mouvements_stock') }} m
    join {{ source('dwh', 'dim_produit') }} dp on m.produit_sk = dp.produit_sk
    group by m.date_sk, dp.produit_id, m.entrepot_sk
),

physique_cumul as (
    select
        g.date_sk,
        g.date_jour,
        g.produit_sk,
        g.produit_id,
        g.entrepot_sk,
        greatest(
            0,
            sum(coalesce(mj.delta_jour, 0)) over (
                partition by g.produit_id, g.entrepot_sk
                order by g.date_sk
            )::int
        ) as stock_physique
    from grille_base g
    left join mouvements_jour mj
      on g.date_sk = mj.date_sk
     and g.produit_id = mj.produit_id
     and g.entrepot_sk = mj.entrepot_sk
),

commandes_pending as (
    select
        c.order_id,
        c.date_commande,
        re.entite_id as produit_id,
        c.quantite::int as quantite_reservee
    from {{ ref('stg_b2b_commandes') }} c
    join {{ ref('ref_correspondances') }} re
      on re.source_systeme = 'b2b'
     and re.type_entite = 'PRODUIT'
     and re.reference_externe = c.sku
    where c.statut = 'PENDING'
      and c.quantite is not null
      and c.quantite > 0
      and c.date_commande is not null
      and c.date_commande <= current_date
      and not exists (
          select 1
          from {{ ref('stg_mouvements_stock') }} m
          where m.ref_document = c.order_id
            and m.type_mvt = 'SORTIE'
      )
),

reserve_jour as (
    select
        pc.date_sk,
        pc.produit_sk,
        pc.entrepot_sk,
        pc.stock_physique,
        coalesce(sum(cp.quantite_reservee), 0)::int as stock_reserve
    from physique_cumul pc
    left join commandes_pending cp
      on pc.produit_id = cp.produit_id
     and pc.date_jour >= cp.date_commande
    group by pc.date_sk, pc.produit_sk, pc.entrepot_sk, pc.stock_physique
)

select
    date_sk,
    produit_sk,
    entrepot_sk,
    stock_physique,
    stock_reserve,
    greatest(0, stock_physique - stock_reserve) as stock_disponible
from reserve_jour
