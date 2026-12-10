select
    date_sk,
    produit_sk,
    entrepot_sk,
    count(*) as nb_lignes
from {{ ref('fait_stock_jour') }}
group by date_sk, produit_sk, entrepot_sk
having count(*) > 1
