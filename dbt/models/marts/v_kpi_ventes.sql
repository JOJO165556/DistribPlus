{{ config(materialized='view') }}

with ventes as (
    select * from {{ ref('stg_ventes') }}
    where statut = 'VALIDE'
)

select
    t.annee,
    t.mois,
    trim(t.mois_nom) as mois_nom,
    c.code as canal,
    p.categorie,
    count(distinct f.commande_id) as nb_commandes,
    count(*) as nb_lignes,
    sum(f.quantite) as quantites_vendues,
    round(sum(f.montant_ht), 2) as ca_ht,
    round(sum(f.marge), 2) as marge_brute,
    round(
        case
            when sum(f.montant_ht) > 0 then (sum(f.marge) / sum(f.montant_ht)) * 100
            else 0
        end,
        2
    ) as taux_marge_pct,
    round(
        case
            when count(distinct f.commande_id) > 0
                then sum(f.montant_ht) / count(distinct f.commande_id)
            else 0
        end,
        2
    ) as panier_moyen
from ventes f
join {{ source('dwh', 'dim_temps') }} t on f.date_sk = t.date_sk
join {{ source('dwh', 'dim_canal') }} c on f.canal_sk = c.canal_sk
join {{ source('dwh', 'dim_produit') }} p on f.produit_sk = p.produit_sk
group by t.annee, t.mois, trim(t.mois_nom), c.code, p.categorie
