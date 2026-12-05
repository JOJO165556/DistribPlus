"""
Orchestration des flux d'ingestion (Caisse, Portail B2B, Export Stock).
Chaque flux s'exécute de manière isolée et produit son rapport qualité.
"""
from pathlib import Path
from typing import Any

from src.connectors.caisse import ingest_caisse_to_staging
from src.connectors.b2b import ingest_b2b_to_staging
from src.connectors.stock import ingest_stock_to_staging
from src.quality.caisse import validate_and_clean_caisse_batch
from src.quality.b2b import validate_and_clean_b2b_batch
from src.quality.stock import validate_and_clean_stock_batch
from src.quality.evaluator import evaluate_lot_quality
from src.loading.caisse import load_valid_sales_to_dwh
from src.loading.stock import load_valid_stock_to_dwh
from src.loading.stock_daily import refresh_daily_stock


def run_b2b_pipeline(file_path: Path) -> dict[str, Any]:
    """Exécute le pipeline complet pour le flux Portail B2B."""
    lot_id, nb_lues = ingest_b2b_to_staging(file_path)
    valid_rows, rejected_rows = validate_and_clean_b2b_batch(lot_id)
    nb_chargees = load_valid_sales_to_dwh(
        valid_rows=valid_rows,
        lot_id=lot_id,
        nb_rejected=len(rejected_rows),
        source="b2b",
        canal_sk=2,
        cmd_key="commande_id",
    )
    kpi = evaluate_lot_quality(lot_id=lot_id)
    return {
        "source": "b2b",
        "lot_id": lot_id,
        "lues": nb_lues,
        "chargees": nb_chargees,
        "rejetees": len(rejected_rows),
        "statut_qualite": kpi["statut_qualite"],
        "taux_detection": kpi["taux_detection_reel"],
    }


def run_stock_pipeline(file_path: Path) -> dict[str, Any]:
    """Exécute le pipeline complet pour le flux Export Stock."""
    lot_id, nb_lues = ingest_stock_to_staging(file_path)
    valid_rows, rejected_rows, corrections = validate_and_clean_stock_batch(lot_id)
    nb_chargees = load_valid_stock_to_dwh(valid_rows, lot_id, len(rejected_rows))
    kpi = evaluate_lot_quality(lot_id=lot_id)
    return {
        "source": "stock",
        "lot_id": lot_id,
        "lues": nb_lues,
        "chargees": nb_chargees,
        "rejetees": len(rejected_rows),
        "corrections": len(corrections),
        "statut_qualite": kpi["statut_qualite"],
        "taux_detection": kpi["taux_detection_reel"],
    }


def run_caisse_flow(file_path: Path) -> dict[str, Any]:
    """Exécute le pipeline complet pour le flux Caisse."""
    lot_id, nb_lues = ingest_caisse_to_staging(file_path)
    valid_rows, rejected_rows, corrections = validate_and_clean_caisse_batch(lot_id)
    nb_chargees = load_valid_sales_to_dwh(valid_rows, lot_id, len(rejected_rows))
    kpi = evaluate_lot_quality(lot_id=lot_id)
    return {
        "source": "caisse",
        "lot_id": lot_id,
        "lues": nb_lues,
        "chargees": nb_chargees,
        "rejetees": len(rejected_rows),
        "corrections": len(corrections),
        "statut_qualite": kpi["statut_qualite"],
        "taux_detection": kpi["taux_detection_reel"],
    }


def run_all(inbox_dir: Path = Path("data/inbox")) -> list[dict[str, Any]]:
    """Exécute les trois flux en isolant les erreurs éventuelles par source."""
    pipelines = [
        ("caisse", run_caisse_flow, inbox_dir / "ventes_caisse.csv"),
        ("b2b", run_b2b_pipeline, inbox_dir / "commandes_b2b.json"),
        ("stock", run_stock_pipeline, inbox_dir / "mouvements_stock.csv"),
    ]
    results = []
    for name, fn, path in pipelines:
        try:
            res = fn(path)
            results.append(res)
        except Exception as exc:
            results.append({"source": name, "erreur": str(exc)})
    try:
        results.append({"source": "stock_daily", **refresh_daily_stock()})
    except Exception as exc:
        results.append({"source": "stock_daily", "erreur": str(exc)})
    return results


if __name__ == "__main__":
    inbox = Path("data/inbox")
    print("Exécution B2B et Stock :")
    print("  B2B   ->", run_b2b_pipeline(inbox / "commandes_b2b.json"))
    print("  Stock ->", run_stock_pipeline(inbox / "mouvements_stock.csv"))
