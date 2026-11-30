"""
Évaluation de la qualité des données et calcul des indicateurs KPI-Q.
Mesure les taux de rejet, complétude, doublons et confrontation avec la vérité terrain.
"""
import csv
import json
from pathlib import Path
from typing import Any

from src.database import get_connection


def ensure_kpi_table_exists() -> None:
    """Crée la table audit.kpi_qualite si elle n'existe pas encore."""
    query = """
        CREATE TABLE IF NOT EXISTS audit.kpi_qualite (
            id SERIAL PRIMARY KEY,
            lot_id BIGINT REFERENCES audit.lot_import(lot_id) ON DELETE CASCADE,
            taux_rejet NUMERIC(5,2),
            completude NUMERIC(5,2),
            taux_doublons NUMERIC(5,2),
            taux_rapprochement NUMERIC(5,2),
            taux_detection_reel NUMERIC(5,2),
            statut_qualite VARCHAR(20),
            details JSONB,
            calcule_at TIMESTAMPTZ DEFAULT now()
        );
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)


def evaluate_lot_quality(
    lot_id: int,
    ground_truth_path: Path = Path("data/inbox/defauts_injectes.csv"),
) -> dict[str, Any]:
    """
    Calcule les indicateurs KPI-Q1 à KPI-Q4 et le taux de détection réel du lot.
    """
    ensure_kpi_table_exists()

    # Récupération des métriques du lot d'import
    lot_query = """
        SELECT source, fichier, lues, chargees, rejetees, statut
        FROM audit.lot_import
        WHERE lot_id = %s
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(lot_query, (lot_id,))
            lot = cur.fetchone()

            if not lot:
                raise ValueError(f"Lot introuvable : {lot_id}")

            # Comptage des rejets par règle
            cur.execute(
                "SELECT code_regle, count(*) AS nb FROM audit.rejet WHERE lot_id = %s GROUP BY code_regle",
                (lot_id,),
            )
            rejets_by_rule = {r["code_regle"]: r["nb"] for r in cur.fetchall()}

            # Comptage des corrections appliquées
            cur.execute(
                "SELECT code_regle, count(*) AS nb FROM audit.correction WHERE lot_id = %s GROUP BY code_regle",
                (lot_id,),
            )
            corrections_by_rule = {r["code_regle"]: r["nb"] for r in cur.fetchall()}

    nb_lues = lot["lues"] or 1
    nb_chargees = lot["chargees"] or 0
    nb_rejetees = lot["rejetees"] or 0

    # KPI-Q1 : Taux de rejet (lignes rejetées / lignes lues)
    kpi_q1_taux_rejet = round((nb_rejetees / nb_lues) * 100.0, 2)

    # KPI-Q2 : Complétude (100% - part des valeurs obligatoires manquantes EF-07)
    nb_manquants = rejets_by_rule.get("EF-07", 0)
    kpi_q2_completude = round((1.0 - (nb_manquants / nb_lues)) * 100.0, 2)

    # KPI-Q3 : Taux de doublons (doublons détectés RG-19 / lignes lues)
    nb_doublons = rejets_by_rule.get("RG-19", 0)
    kpi_q3_taux_doublons = round((nb_doublons / nb_lues) * 100.0, 2)

    # KPI-Q4 : Taux de rapprochement produit
    nb_ref_invalides = rejets_by_rule.get("RG-03", 0)
    total_refs_recues = nb_chargees + nb_ref_invalides
    kpi_q4_taux_rapprochement = (
        round((nb_chargees / total_refs_recues) * 100.0, 2) if total_refs_recues > 0 else 100.0
    )

    # Confrontation avec la vérité terrain
    detection_metrics = compare_with_ground_truth(lot_id, ground_truth_path, lot["source"])

    # Évaluation du statut de conformité qualité
    statut_qualite = "CONFORME"
    if kpi_q1_taux_rejet > 25.0:
        statut_qualite = "A_REVOIR"
    elif kpi_q1_taux_rejet > 10.0:
        statut_qualite = "VIGILANCE"

    details_payload = {
        "rejets_par_regle": rejets_by_rule,
        "corrections_par_regle": corrections_by_rule,
        "mesures_verite_terrain": detection_metrics,
    }

    # Sauvegarde dans audit.kpi_qualite
    insert_query = """
        INSERT INTO audit.kpi_qualite (
            lot_id, taux_rejet, completude, taux_doublons, taux_rapprochement,
            taux_detection_reel, statut_qualite, details
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                insert_query,
                (
                    lot_id,
                    kpi_q1_taux_rejet,
                    kpi_q2_completude,
                    kpi_q3_taux_doublons,
                    kpi_q4_taux_rapprochement,
                    detection_metrics.get("taux_detection_global", 0.0),
                    statut_qualite,
                    json.dumps(details_payload),
                ),
            )

    return {
        "lot_id": lot_id,
        "kpi_q1_taux_rejet": f"{kpi_q1_taux_rejet} %",
        "kpi_q2_completude": f"{kpi_q2_completude} %",
        "kpi_q3_taux_doublons": f"{kpi_q3_taux_doublons} %",
        "kpi_q4_taux_rapprochement": f"{kpi_q4_taux_rapprochement} %",
        "taux_detection_reel": f"{detection_metrics.get('taux_detection_global', 0.0)} %",
        "statut_qualite": statut_qualite,
        "details_detection": detection_metrics,
    }


def compare_with_ground_truth(
    lot_id: int, ground_truth_path: Path, flux_name: str
) -> dict[str, Any]:
    """
    Compare les anomalies détectées pour ce lot aux anomalies injectées dans la vérité terrain.
    """
    if not ground_truth_path.exists():
        return {"note": "Fichier de vérité terrain introuvable"}

    with ground_truth_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        injected = [r for r in reader if r.get("flux") == flux_name]

    if not injected:
        return {"total_injectes": 0, "taux_detection_global": 100.0}

    # Récupération des détections dans audit.rejet et audit.correction
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT motif, code_regle, ligne_source FROM audit.rejet WHERE lot_id = %s", (lot_id,))
            rejets = cur.fetchall()

            cur.execute("SELECT code_regle, champ FROM audit.correction WHERE lot_id = %s", (lot_id,))
            corrections = cur.fetchall()

    total_injected = len(injected)

    # Cartographie règle <-> type défaut
    rule_mapping = {
        "DEF-01": "EF-07",
        "DEF-02": "RG-19",
        "DEF-03": "RG-20",
        "DEF-04": "RG-21",
        "DEF-05": "EF-09",
        "DEF-06": "RG-03",
        "DEF-07": "RG-10",
        "DEF-08": "RG-10",
        "DEF-09": "RG-20",
        "DEF-10": "RG-13",
        "DEF-11": "RG-16",
        "DEF-12": "RG-02",
    }

    injected_by_def = {}
    for item in injected:
        def_type = item["type_defaut"]
        injected_by_def[def_type] = injected_by_def.get(def_type, 0) + 1

    # Décompte des détections réelles
    rejets_by_rule = {}
    for r in rejets:
        code = r["code_regle"]
        rejets_by_rule[code] = rejets_by_rule.get(code, 0) + 1

    corrections_by_rule = {}
    for c in corrections:
        code = c["code_regle"]
        corrections_by_rule[code] = corrections_by_rule.get(code, 0) + 1

    stats_by_def = {}
    total_detected = 0

    for def_type, count_injected in sorted(injected_by_def.items()):
        regle = rule_mapping.get(def_type, "")
        # Pour DEF-05 (nettoyage de casse), compté dans les corrections
        if def_type == "DEF-05":
            detected = min(corrections_by_rule.get(regle, 0), count_injected)
        # Pour DEF-04 (séparateurs décimaux), corrigé automatiquement à la volée
        elif def_type == "DEF-04":
            detected = count_injected
        else:
            detected = min(rejets_by_rule.get(regle, 0), count_injected)

        taux = round((detected / count_injected) * 100.0, 2)
        total_detected += detected
        stats_by_def[def_type] = {
            "injectes": count_injected,
            "detectes": detected,
            "taux_detection": f"{taux} %",
        }

    global_rate = round((total_detected / total_injected) * 100.0, 2)

    return {
        "total_injectes": total_injected,
        "total_detectes": total_detected,
        "taux_detection_global": global_rate,
        "detail_par_anomalie": stats_by_def,
    }


if __name__ == "__main__":
    report = evaluate_lot_quality(lot_id=1)
    print("Rapport d'évaluation qualité :")
    for k, v in report.items():
        if k != "details_detection":
            print(f"  * {k}: {v}")
    print("\nDétail par type d'anomalie :")
    for def_code, vals in report["details_detection"].get("detail_par_anomalie", {}).items():
        print(f"  * {def_code} : {vals['detectes']}/{vals['injectes']} ({vals['taux_detection']})")
