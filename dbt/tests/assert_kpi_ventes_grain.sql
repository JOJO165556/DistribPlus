select
    annee,
    mois,
    canal,
    categorie,
    count(*) as nb_lignes
from {{ ref('v_kpi_ventes') }}
group by annee, mois, canal, categorie
having count(*) > 1
