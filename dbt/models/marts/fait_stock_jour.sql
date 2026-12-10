{{ config(
    materialized='incremental',
    unique_key=['date_sk', 'produit_sk', 'entrepot_sk'],
    on_schema_change='fail',
    post_hooks=[
        "analyze {{ this }}",
        "delete from {{ this }} where produit_sk not in (select produit_sk from {{ source('dwh', 'dim_produit') }} where est_courant)"
    ]
) }}

with bornes as (
    select
        min(t.date_jour) as date_min,
        max(t.date_jour) as date_max
    from {{ ref('stg_mouvements_stock') }} m
    join {{ source('dwh', 'dim_temps') }} t on m.date_sk = t.date_sk
),

{% if is_incremental() %}
reprise as (
    select (max(t.date_jour) - interval '7 days')::date as date_reprise
    from {{ this }} s
    join {{ source('dwh', 'dim_temps') }} t on s.date_sk = t.date_sk
),
{% else %}
reprise as (
    select date_min as date_reprise from bornes
),
{% endif %}

calendrier as (
    select t.date_sk, t.date_jour
    from {{ source('dwh', 'dim_temps') }} t
    cross join bornes b
    cross join reprise r
    where t.date_jour between greatest(b.date_min, r.date_reprise) and b.date_max
),

produits_actifs as (
    select produit_sk, produit_id
    from {{ ref('ref_produits') }}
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

{% if is_incremental() %}
stock_amont as (
    select s.produit_sk, s.entrepot_sk, s.stock_physique
    from {{ this }} s
    cross join reprise r
    join {{ source('dwh', 'dim_temps') }} t on s.date_sk = t.date_sk
    where t.date_jour = r.date_reprise - interval '1 day'
),
{% else %}
stock_amont as (
    select null::bigint as produit_sk, null::smallint as entrepot_sk, 0::int as stock_physique
    where false
),
{% endif %}

mouvements_jour as (
    select
        m.date_sk,
        dp.produit_id,
        m.entrepot_sk,
        sum(
            case
                when m.type_mvt = 'SORTIE' then -m.quantite
                when m.type_mvt = 'INVENTAIRE' then 0
                else m.quantite
            end
        ) as delta_jour,
        (array_agg(m.quantite order by m.mvt_sk desc)
            filter (where m.type_mvt = 'INVENTAIRE'))[1] as niveau_inventaire
    from {{ ref('stg_mouvements_stock') }} m
    join {{ source('dwh', 'dim_produit') }} dp on m.produit_sk = dp.produit_sk
    group by m.date_sk, dp.produit_id, m.entrepot_sk
),

jours as (
    select
        g.date_sk,
        g.date_jour,
        g.produit_sk,
        g.produit_id,
        g.entrepot_sk,
        coalesce(mj.delta_jour, 0) as delta_jour,
        mj.niveau_inventaire,
        coalesce(sa.stock_physique, 0) as stock_amont
    from grille_base g
    left join mouvements_jour mj
      on g.date_sk = mj.date_sk
     and g.produit_id = mj.produit_id
     and g.entrepot_sk = mj.entrepot_sk
    left join stock_amont sa
      on g.produit_sk = sa.produit_sk
     and g.entrepot_sk = sa.entrepot_sk
),

cumul as (
    select
        j.*,
        row_number() over w as rang
    from jours j
    window w as (partition by j.produit_id, j.entrepot_sk order by j.date_sk)
),

cumul_delta as (
    select
        c.*,
        sum(
            c.delta_jour
            + case when c.rang = 1 then c.stock_amont else 0 end
        ) over (partition by c.produit_id, c.entrepot_sk order by c.date_sk) as delta_cumule,
        count(c.niveau_inventaire) over (
            partition by c.produit_id, c.entrepot_sk order by c.date_sk
        ) as nb_inventaires
    from cumul c
),

physique_cumul as (
    select
        date_sk,
        date_jour,
        produit_sk,
        produit_id,
        entrepot_sk,
        delta_cumule - delta_jour as delta_avant,
        delta_cumule,
        niveau_inventaire,
        nb_inventaires
    from cumul_delta
),

avec_reference as (
    select
        *,
        first_value(niveau_inventaire) over (
            partition by produit_id, entrepot_sk, nb_inventaires
            order by date_sk
            rows between unbounded preceding and unbounded following
        ) as niveau_reference,
        first_value(delta_avant) over (
            partition by produit_id, entrepot_sk, nb_inventaires
            order by date_sk
            rows between unbounded preceding and unbounded following
        ) as delta_reference
    from physique_cumul
),

stock_physique_calcule as (
    select
        date_sk,
        date_jour,
        produit_sk,
        produit_id,
        entrepot_sk,
        case
            when nb_inventaires > 0 then niveau_reference + (delta_cumule - delta_reference)
            else delta_cumule
        end as stock_cumule
    from avec_reference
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
    join {{ source('dwh', 'dim_produit') }} dp
      on dp.produit_id = re.entite_id
     and dp.est_courant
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
            and m.produit_sk = dp.produit_sk
      )
),

entrepot_reception as (
    select date_sk, produit_id, entrepot_sk
    from (
        select
            date_sk,
            produit_id,
            entrepot_sk,
            row_number() over (
                partition by date_sk, produit_id
                order by stock_cumule desc, entrepot_sk
            ) as rang_entrepot
        from stock_physique_calcule
    ) classe
    where rang_entrepot = 1
),

reserve_jour as (
    select
        pc.date_sk,
        pc.produit_sk,
        pc.entrepot_sk,
        pc.stock_cumule,
        coalesce(
            sum(cp.quantite_reservee) filter (where er.entrepot_sk = pc.entrepot_sk),
            0
        )::int as stock_reserve
    from stock_physique_calcule pc
    left join entrepot_reception er
      on pc.date_sk = er.date_sk
     and pc.produit_id = er.produit_id
    left join commandes_pending cp
      on pc.produit_id = cp.produit_id
     and pc.date_jour >= cp.date_commande
    group by pc.date_sk, pc.produit_sk, pc.entrepot_sk, pc.stock_cumule
)

select
    date_sk,
    produit_sk,
    entrepot_sk,
    greatest(0, stock_cumule)::int as stock_physique,
    stock_reserve,
    greatest(0, greatest(0, stock_cumule) - stock_reserve)::int as stock_disponible
from reserve_jour
