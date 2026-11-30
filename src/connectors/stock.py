"""
Connecteur d'ingestion pour le flux Export Stock (CSV, séparateur ',').
Charge les mouvements bruts dans staging.stock_raw.
"""
import csv
from pathlib import Path

from src.connectors.caisse import create_import_lot
from src.database import get_connection


def ingest_stock_to_staging(file_path: Path) -> tuple[int, int]:
    """
    Lit le fichier CSV des mouvements de stock et copie les données brutes dans staging.stock_raw.
    Retourne l'identifiant du lot et le nombre de lignes insérées.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter=","))

    lot_id = create_import_lot(source="stock", file_name=file_path.name, total_rows=len(rows))

    insert_query = """
        INSERT INTO staging.stock_raw (
            lot_id, mvt_id, date_mvt, code_article, type_mvt,
            quantite, entrepot, motif, ref_document
        )
        VALUES (
            %(lot_id)s, %(mvt_id)s, %(date_mvt)s, %(code_article)s, %(type_mvt)s,
            %(quantite)s, %(entrepot)s, %(motif)s, %(ref_document)s
        )
    """
    payload = [
        {
            "lot_id": lot_id,
            "mvt_id": r.get("mvt_id"),
            "date_mvt": r.get("date_mvt"),
            "code_article": r.get("code_article"),
            "type_mvt": r.get("type_mvt"),
            "quantite": r.get("quantite"),
            "entrepot": r.get("entrepot"),
            "motif": r.get("motif"),
            "ref_document": r.get("ref_document"),
        }
        for r in rows
    ]

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(insert_query, payload)

    return lot_id, len(payload)
