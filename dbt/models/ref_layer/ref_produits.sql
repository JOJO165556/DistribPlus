with source as (
    select * from {{ source('dwh', 'dim_produit') }}
)

select
    produit_sk,
    produit_id,
    libelle,
    categorie,
    cout_standard,
    prix_base,
    date_debut
from source
where est_courant
