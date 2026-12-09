with source as (
    select * from {{ source('dwh', 'dim_client') }}
)

select
    client_sk,
    client_id,
    raison_sociale,
    categorie_client,
    date_debut
from source
where est_courant
