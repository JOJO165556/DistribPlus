"""
Chargement des mouvements de stock validés dans dwh.fait_mouvement_stock.
"""
from collections import defaultdict
from typing import Any

from src.database import get_connection
from src.loading.caisse import _close_lot, _resolve_scd2_row


def load_valid_stock_to_dwh(
    valid_rows: list[dict[str, Any]],
    lot_id: int,
    nb_rejected: int,
) -> int:
    """
    Insère les mouvements de stock validés dans dwh.fait_mouvement_stock et clôture le lot.
    """
    if not valid_rows:
        _close_lot(lot_id=lot_id, chargees=0, rejetees=nb_rejected)
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT produit_id, produit_sk, date_debut, date_fin, est_courant "
                "FROM dwh.dim_produit ORDER BY date_debut ASC"
            )
            prod_versions: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in cur.fetchall():
                prod_versions[r["produit_id"]].append(r)

    payload = []
    for r in valid_rows:
        pid = r["produit_id"]
        mvt_date = r["date_mvt"].date()
        produit_sk = _resolve_scd2_row(prod_versions[pid], mvt_date)["produit_sk"]

        payload.append({
            "mvt_id": r["mvt_id"],
            "date_sk": r["date_sk"],
            "produit_sk": produit_sk,
            "entrepot_sk": r["entrepot_sk"],
            "type_mvt": r["type_mvt"],
            "quantite": r["quantite"],
            "motif": r["motif"],
            "ref_document": r["ref_document"],
            "lot_id": lot_id,
        })

    insert_query = """
        INSERT INTO dwh.fait_mouvement_stock (
            mvt_id, date_sk, produit_sk, entrepot_sk, type_mvt,
            quantite, motif, ref_document, lot_id
        )
        VALUES (
            %(mvt_id)s, %(date_sk)s, %(produit_sk)s, %(entrepot_sk)s, %(type_mvt)s,
            %(quantite)s, %(motif)s, %(ref_document)s, %(lot_id)s
        )
        ON CONFLICT (mvt_id) DO NOTHING
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(insert_query, payload)

    _close_lot(lot_id=lot_id, chargees=len(payload), rejetees=nb_rejected)
    return len(payload)
