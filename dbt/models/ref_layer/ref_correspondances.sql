with source as (
    select * from {{ source('ref', 'ref_externe') }}
)

select
    type_entite,
    source as source_systeme,
    reference_externe,
    entite_id
from source
