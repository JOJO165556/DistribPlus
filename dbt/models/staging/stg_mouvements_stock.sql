{{ config(materialized='view') }}

with source as (
    select * from {{ source('dwh', 'fait_mouvement_stock') }}
)

select
    mvt_sk,
    mvt_id,
    date_sk,
    produit_sk,
    entrepot_sk,
    type_mvt,
    quantite,
    motif,
    ref_document,
    lot_id
from source
