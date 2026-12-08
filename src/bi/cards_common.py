"""
Cartes communes : fraîcheur des données et valeurs des filtres
"""

from __future__ import annotations

from src.bi.specs import CardSpec

COMMON_CARDS: tuple[CardSpec, ...] = (
    # Cartes communes
    CardSpec(
        key="maj",
        name="Dernière mise à jour des données",
        description="Date du dernier lot importé avec succès (UTC).",
        sql="""
        SELECT TO_CHAR(
            MAX(fin) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI'
        ) AS derniere_maj_utc
        FROM audit.lot_import
        WHERE statut <> 'ECHEC';
    """,
        display="scalar",
    ),
    # Valeurs des filtres
    CardSpec(
        key="filter_periodes",
        name="Valeurs de filtre — Périodes disponibles",
        description="Alimente le filtre Période du tableau de bord Ventes.",
        sql="""
        SELECT DISTINCT CONCAT(annee, '-', LPAD(mois::text, 2, '0')) AS periode
        FROM dwh.v_kpi_ventes
        ORDER BY periode;
    """,
        display="table",
    ),
    CardSpec(
        key="filter_canaux",
        name="Valeurs de filtre — Canaux disponibles",
        description="Alimente le filtre Canal du tableau de bord Ventes.",
        sql="""
        SELECT DISTINCT canal
        FROM dwh.v_kpi_ventes
        ORDER BY canal;
    """,
        display="table",
    ),
)
