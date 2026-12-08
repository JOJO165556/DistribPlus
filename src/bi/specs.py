"""
Modèles de description des cartes et des tableaux de bord Metabase
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DATABASE_NAME = "Entrepôt Analytique"
COLLECTION_NAME = "Tableaux de bord"
GRID_COLUMNS = 24


# Définitions des cartes et des tableaux de bord
@dataclass(frozen=True)
class TemplateTag:
    """Variable SQL exposée comme filtre de tableau de bord"""

    name: str
    display_name: str
    type: str = "text"


@dataclass(frozen=True)
class CardSpec:
    """Question native (carte) à provisionner"""

    key: str
    name: str
    sql: str
    display: str
    description: str = ""
    template_tags: tuple[TemplateTag, ...] = ()
    visualization_settings: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DashboardSpec:
    """Tableau de bord et positionnement de ses cartes (grille 24 colonnes)"""

    key: str
    name: str
    description: str
    filters: tuple[str, ...]
    layout: tuple[tuple[str, int, int, int, int], ...]
