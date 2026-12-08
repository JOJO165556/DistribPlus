"""
Catalogue des cartes et tableaux de bord à provisionner
"""

from __future__ import annotations

from src.bi.cards_common import COMMON_CARDS
from src.bi.cards_quality import QUALITY_CARDS
from src.bi.cards_sales import SALES_CARDS
from src.bi.cards_stock import STOCK_CARDS
from src.bi.specs import CardSpec, DashboardSpec


def build_cards() -> list[CardSpec]:
    """Retourne la définition de toutes les cartes provisionnées"""
    return [*COMMON_CARDS, *SALES_CARDS, *STOCK_CARDS, *QUALITY_CARDS]


def build_dashboards() -> tuple[DashboardSpec, ...]:
    """Retourne les trois tableaux de bord et leur disposition"""
    return (
        DashboardSpec(
            key="ventes",
            name="Ventes",
            description=(
                "Chiffre d'affaires, marge et performance par canal et catégorie. "
                "Filtrable par période et par canal."
            ),
            filters=("periode", "canal"),
            layout=(
                ("ca_total", 0, 0, 4, 3),
                ("marge_totale", 0, 4, 4, 3),
                ("taux_marge", 0, 8, 4, 3),
                ("panier_moyen", 0, 12, 4, 3),
                ("quantites_vendues", 0, 16, 4, 3),
                ("maj", 0, 20, 4, 3),
                ("ca_canal_mois", 3, 0, 12, 7),
                ("ca_categorie", 3, 12, 12, 7),
                ("top_produits", 10, 0, 24, 7),
            ),
        ),
        DashboardSpec(
            key="stock",
            name="Stock",
            description=(
                "État du stock disponible, alertes de rupture, couverture, "
                "rotation et produits dormants."
            ),
            filters=(),
            layout=(
                ("stock_ruptures", 0, 0, 4, 3),
                ("stock_alertes_couverture", 0, 4, 4, 3),
                ("stock_couverture_moy", 0, 8, 4, 3),
                ("stock_rotation_moy", 0, 12, 4, 3),
                ("stock_valeur", 0, 16, 4, 3),
                ("maj", 0, 20, 4, 3),
                ("stock_categorie", 3, 0, 24, 7),
                ("stock_alertes", 10, 0, 12, 8),
                ("stock_dormants", 10, 12, 12, 8),
            ),
        ),
        DashboardSpec(
            key="qualite",
            name="Qualité des données",
            description=(
                "Suivi des lots d'import, rejets, corrections tracées et indicateurs KPI-Q1 à Q4."
            ),
            filters=(),
            layout=(
                ("qualite_taux_rejet", 0, 0, 4, 3),
                ("qualite_completude", 0, 4, 4, 3),
                ("qualite_doublons", 0, 8, 4, 3),
                ("qualite_rapprochement", 0, 12, 4, 3),
                ("qualite_detection", 0, 16, 4, 3),
                ("maj", 0, 20, 4, 3),
                ("qualite_lots", 3, 0, 24, 6),
                ("qualite_rejets_regle", 9, 0, 12, 7),
                ("qualite_corrections", 9, 12, 12, 7),
            ),
        ),
    )
