"""
Cartes du tableau de bord Qualité des données
"""

from __future__ import annotations

from src.bi.specs import CardSpec

QUALITY_CARDS: tuple[CardSpec, ...] = (
    # Dashboard Qualité
    CardSpec(
        key="qualite_taux_rejet",
        name="Taux de rejet — dernier lot (%)",
        description="KPI-Q1 — dernier lot importé.",
        sql="""
        SELECT ROUND(taux_rejet, 2) AS taux_rejet_pct
        FROM audit.kpi_qualite
        ORDER BY id DESC
        LIMIT 1;
    """,
        display="scalar",
    ),
    CardSpec(
        key="qualite_completude",
        name="Complétude — dernier lot (%)",
        description="KPI-Q2 — dernier lot importé.",
        sql="""
        SELECT ROUND(completude, 2) AS completude_pct
        FROM audit.kpi_qualite
        ORDER BY id DESC
        LIMIT 1;
    """,
        display="scalar",
    ),
    CardSpec(
        key="qualite_doublons",
        name="Taux de doublons — dernier lot (%)",
        description="KPI-Q3 — dernier lot importé.",
        sql="""
        SELECT ROUND(taux_doublons, 2) AS taux_doublons_pct
        FROM audit.kpi_qualite
        ORDER BY id DESC
        LIMIT 1;
    """,
        display="scalar",
    ),
    CardSpec(
        key="qualite_rapprochement",
        name="Taux de rapprochement — dernier lot (%)",
        description="KPI-Q4 — dernier lot importé.",
        sql="""
        SELECT ROUND(taux_rapprochement, 2) AS taux_rapprochement_pct
        FROM audit.kpi_qualite
        ORDER BY id DESC
        LIMIT 1;
    """,
        display="scalar",
    ),
    CardSpec(
        key="qualite_detection",
        name="Taux de détection réel — dernier lot (%)",
        description="Part des défauts injectés effectivement détectés.",
        sql="""
        SELECT ROUND(taux_detection_reel, 2) AS taux_detection_pct
        FROM audit.kpi_qualite
        ORDER BY id DESC
        LIMIT 1;
    """,
        display="scalar",
    ),
    CardSpec(
        key="qualite_lots",
        name="Indicateurs qualité par lot d'import (KPI-Q1 à Q4)",
        description="Suivi des KPI-Q et du taux de détection par lot.",
        sql="""
        SELECT
            l.lot_id,
            l.source,
            l.fichier,
            l.lues,
            l.chargees,
            l.rejetees,
            k.taux_rejet,
            k.completude,
            k.taux_doublons,
            k.taux_rapprochement,
            k.taux_detection_reel,
            k.statut_qualite
        FROM audit.lot_import l
        JOIN audit.kpi_qualite k ON l.lot_id = k.lot_id
        ORDER BY l.lot_id DESC;
    """,
        display="table",
    ),
    CardSpec(
        key="qualite_rejets_regle",
        name="Répartition des rejets par règle de gestion",
        description="Volume de rejets par code règle (RG-xx, EF-xx).",
        sql="""
        SELECT code_regle, COUNT(*) AS nb_rejets
        FROM audit.rejet
        GROUP BY code_regle
        ORDER BY nb_rejets DESC;
    """,
        display="bar",
        visualization_settings={
            "graph.dimensions": ["code_regle"],
            "graph.metrics": ["nb_rejets"],
        },
    ),
    CardSpec(
        key="qualite_corrections",
        name="Corrections automatiques tracées par champ",
        description="Corrections appliquées et journalisées dans audit.correction.",
        sql="""
        SELECT code_regle, champ, COUNT(*) AS nb_corrections
        FROM audit.correction
        GROUP BY code_regle, champ
        ORDER BY nb_corrections DESC;
    """,
        display="table",
    ),
)
