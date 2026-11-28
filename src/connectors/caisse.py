"""
Connecteur d'ingestion pour le flux Caisse.
Lit le fichier source et charge les données brutes dans la couche de staging.
"""
import csv
from pathlib import Path
from typing import Any

from src.database import get_connection


def create_import_lot(source: str, file_name: str, total_rows: int) -> int:
    """Ouvre un lot d'import dans la table d'audit."""
    query = """
        INSERT INTO audit.lot_import (source, fichier, statut, lues)
        VALUES (%s, %s, 'EN_COURS', %s)
        RETURNING lot_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (source, file_name, total_rows))
            result = cur.fetchone()
            lot_id = result["lot_id"] if isinstance(result, dict) else result[0]
            return lot_id


def ingest_caisse_to_staging(file_path: Path) -> tuple[int, int]:
    """
    Lit le fichier CSV de caisse et copie les enregistrements bruts dans staging.caisse_raw.
    Retourne l'identifiant du lot créé et le nombre de lignes insérées.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)

    lot_id = create_import_lot(source="caisse", file_name=file_path.name, total_rows=len(rows))

    insert_query = """
        INSERT INTO staging.caisse_raw (
            lot_id, ticket_id, ligne_no, date_vente, ref_produit_caisse,
            designation, client_code, quantite, prix_unitaire, remise_pct, statut
        )
        VALUES (
            %(lot_id)s, %(ticket_id)s, %(ligne_no)s, %(date_vente)s, %(ref_produit_caisse)s,
            %(designation)s, %(client_code)s, %(quantite)s, %(prix_unitaire)s, %(remise_pct)s, %(statut)s
        )
    """

    payload = []
    for r in rows:
        payload.append({
            "lot_id": lot_id,
            "ticket_id": r.get("ticket_id"),
            "ligne_no": r.get("ligne_no"),
            "date_vente": r.get("date_vente"),
            "ref_produit_caisse": r.get("ref_produit_caisse"),
            "designation": r.get("designation"),
            "client_code": r.get("client_code"),
            "quantite": r.get("quantite"),
            "prix_unitaire": r.get("prix_unitaire"),
            "remise_pct": r.get("remise_pct"),
            "statut": r.get("statut"),
        })

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(insert_query, payload)

    return lot_id, len(payload)
