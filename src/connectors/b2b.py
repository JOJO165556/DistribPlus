"""
Connecteur d'ingestion pour le flux Portail B2B (JSON).
Aplatit les lignes de commandes imbriquées et les charge dans staging.b2b_raw.
"""
import json
from pathlib import Path
from typing import Any

from src.connectors.caisse import create_import_lot
from src.database import get_connection


def ingest_b2b_to_staging(file_path: Path) -> tuple[int, int]:
    """
    Lit le fichier JSON B2B et insère les lignes brutes dans staging.b2b_raw.
    Retourne l'identifiant du lot et le nombre de lignes lues.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        orders: list[dict[str, Any]] = json.load(f)

    payload: list[dict[str, Any]] = []
    for order in orders:
        order_id = order.get("order_id")
        created_at = order.get("created_at")
        customer = order.get("customer") or {}
        customer_id = customer.get("id")
        customer_name = customer.get("name")
        status = order.get("status")
        raw_json = json.dumps(order, ensure_ascii=False)

        for line in order.get("lines") or []:
            payload.append({
                "order_id": order_id,
                "created_at": created_at,
                "customer_id": customer_id,
                "customer_name": customer_name,
                "status": status,
                "sku": line.get("sku"),
                "qty": str(line.get("qty")) if line.get("qty") is not None else "",
                "unit_price": str(line.get("unit_price")) if line.get("unit_price") is not None else "",
                "discount": str(line.get("discount")) if line.get("discount") is not None else "",
                "raw_payload": raw_json,
            })

    lot_id = create_import_lot(source="b2b", file_name=file_path.name, total_rows=len(payload))
    for item in payload:
        item["lot_id"] = lot_id

    insert_query = """
        INSERT INTO staging.b2b_raw (
            lot_id, order_id, created_at, customer_id, customer_name,
            status, sku, qty, unit_price, discount, raw_payload
        )
        VALUES (
            %(lot_id)s, %(order_id)s, %(created_at)s, %(customer_id)s, %(customer_name)s,
            %(status)s, %(sku)s, %(qty)s, %(unit_price)s, %(discount)s, %(raw_payload)s
        )
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(insert_query, payload)

    return lot_id, len(payload)
