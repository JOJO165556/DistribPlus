{{ config(materialized='view') }}

with source as (
    select * from {{ source('dwh', 'fait_ventes') }}
)

select
    vente_sk,
    source,
    commande_id,
    ligne_no,
    date_sk,
    produit_sk,
    client_sk,
    canal_sk,
    entrepot_sk,
    quantite,
    prix_unitaire,
    remise_pct,
    cout_unitaire,
    montant_ht,
    marge,
    statut,
    lot_id
from source
