"""
Orchestration du pipeline de bout en bout pour le flux Caisse.
Exécute l'ingestion brute, la validation qualité et le chargement dans le fait ventes.
"""
from pathlib import Path
from typing import Any

from src.connectors.caisse import ingest_caisse_to_staging
from src.quality.caisse import validate_and_clean_caisse_batch
from src.quality.evaluator import evaluate_lot_quality
from src.loading.caisse import load_valid_sales_to_dwh
from src.database import get_connection


def run_caisse_pipeline(file_path: Path) -> dict[str, Any]:
    """Exécute l'intégralité du traitement pour un fichier de vente caisse."""
    # Ingestion brute vers staging
    lot_id, nb_lues = ingest_caisse_to_staging(file_path)

    # Validation qualité, détection des anomalies et enregistrement des rejets
    valid_rows, rejected_rows, corrections = validate_and_clean_caisse_batch(lot_id)

    # Chargement analytique vers dwh.fait_ventes
    nb_chargees = load_valid_sales_to_dwh(valid_rows, lot_id, len(rejected_rows))

    # Calcul des indicateurs qualité du lot
    kpi_report = evaluate_lot_quality(lot_id=lot_id)

    return {
        "lot_id": lot_id,
        "lignes_lues": nb_lues,
        "lignes_valides": len(valid_rows),
        "lignes_rejetees": len(rejected_rows),
        "corrections_appliquees": len(corrections),
        "lignes_chargees_dwh": nb_chargees,
        "statut_qualite": kpi_report["statut_qualite"],
        "taux_rejet": kpi_report["kpi_q1_taux_rejet"],
    }


def display_monthly_revenue_summary() -> None:
    """Affiche un aperçu du chiffre d'affaires et de la marge par mois depuis l'entrepôt."""
    query = """
        SELECT 
            t.annee,
            t.mois,
            t.mois_nom,
            COUNT(*) AS nb_lignes_vente,
            ROUND(SUM(v.montant_ht), 2) AS total_ca_ht,
            ROUND(SUM(v.marge), 2) AS total_marge,
            ROUND((SUM(v.marge) / NULLIF(SUM(v.montant_ht), 0)) * 100, 2) AS taux_marge_pct
        FROM dwh.fait_ventes v
        JOIN dwh.dim_temps t ON v.date_sk = t.date_sk
        WHERE v.statut = 'VALIDE'
        GROUP BY t.annee, t.mois, t.mois_nom
        ORDER BY t.annee, t.mois;
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()

    print("\nSynthèse analytique du chiffre d'affaires mensuel (Caisse) :")
    print(f"{'Période':<15} | {'Ventes':<10} | {'CA HT':<16} | {'Marge':<14} | {'Taux Marge':<10}")
    print("-" * 75)
    for r in rows:
        periode = f"{r['mois_nom'].strip()} {r['annee']}"
        ca = f"{r['total_ca_ht']:,.0f}".replace(",", " ")
        marge = f"{r['total_marge']:,.0f}".replace(",", " ")
        taux = f"{r['taux_marge_pct']:.1f} %"
        print(f"{periode:<15} | {r['nb_lignes_vente']:<10} | {ca:<16} | {marge:<14} | {taux:<10}")


if __name__ == "__main__":
    caisse_file = Path("data/inbox/ventes_caisse.csv")
    print(f"Lancement du pipeline caisse pour : {caisse_file}")
    res = run_caisse_pipeline(caisse_file)
    print("Résultats du traitement :", res)
    display_monthly_revenue_summary()
