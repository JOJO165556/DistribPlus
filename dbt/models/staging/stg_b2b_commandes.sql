{{ config(materialized='view') }}

with source as (
    select * from {{ source('staging', 'b2b_raw') }}
),

dernier_lot as (
    select max(lot_id) as lot_id from source
),

typed as (
    select
        s.lot_id,
        trim(s.order_id) as order_id,
        s.created_at,
        upper(trim(s.sku)) as sku,
        upper(trim(s.status)) as statut,
        case
            when trim(s.qty) ~ '^[0-9]+(\.[0-9]+)?$' then trim(s.qty)::numeric
        end as quantite,
        case
            when s.created_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
                and length(s.created_at) >= 10
                and pg_input_is_valid(substring(s.created_at from 1 for 10), 'date')
                then substring(s.created_at from 1 for 10)::date
        end as date_commande
    from source s
    cross join dernier_lot dl
    where s.lot_id = dl.lot_id
),

lignes as (
    select distinct
        lot_id,
        order_id,
        sku,
        created_at,
        statut,
        quantite,
        date_commande
    from typed
    where order_id is not null
      and sku is not null
),

agrege as (
    select
        max(lot_id) as lot_id,
        order_id,
        sku,
        sum(quantite) as quantite,
        max(date_commande) as date_commande,
        (array_agg(statut order by created_at desc nulls last, statut))[1] as statut
    from lignes
    group by order_id, sku
)

select * from agrege
