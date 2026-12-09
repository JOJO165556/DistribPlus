select
    produit_id,
    entrepot_id,
    count(*) as nb_lignes
from {{ ref('v_kpi_stock') }}
group by produit_id, entrepot_id
having count(*) > 1
