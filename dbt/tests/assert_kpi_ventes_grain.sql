select
    annee,
    mois,
    mois_nom,
    canal,
    categorie,
    count(*) as nb_lignes
from {{ ref('v_kpi_ventes') }}
group by annee, mois, mois_nom, canal, categorie
having count(*) > 1
