{{ config(materialized='view') }}

with source as (
    select * from {{ source('staging', 'b2b_raw') }}
),

typed as (
    select
        order_id,
        created_at,
        upper(trim(sku)) as sku,
        upper(trim(status)) as statut,
        case
            when qty ~ '^[0-9]+(\.[0-9]+)?$' then qty::numeric
        end as quantite,
        case
            when created_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}' then substring(created_at from 1 for 10)::date
        end as date_commande
    from source
),

dedup as (
    select distinct on (order_id, sku)
        order_id,
        date_commande,
        sku,
        statut,
        quantite
    from typed
    where order_id is not null
      and sku is not null
    order by order_id, sku, created_at desc
)

select * from dedup
