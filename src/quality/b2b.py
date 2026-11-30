"""
Module de contrôle qualité et de normalisation pour le flux Portail B2B.
Valide les commandes JSON aplaties, convertit les remises et enregistre les rejets.
"""
from collections import defaultdict
from datetime import datetime
import json
from typing import Any

from src.database import get_connection


def validate_and_clean_b2b_batch(
    lot_id: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Valide les enregistrements bruts du lot dans staging.b2b_raw.
    Retourne (lignes_valides, lignes_rejetees).
    """
    fetch_query = """
        SELECT staging_id, order_id, created_at, customer_id, customer_name,
               status, sku, qty, unit_price, discount
        FROM staging.b2b_raw
        WHERE lot_id = %s
        ORDER BY staging_id ASC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(fetch_query, (lot_id,))
            raw_rows = cur.fetchall()

            cur.execute(
                "SELECT reference_externe, entite_id FROM ref.ref_externe WHERE source = 'b2b' AND type_entite = 'PRODUIT'"
            )
            valid_products_lookup = {r["reference_externe"].upper(): r["entite_id"] for r in cur.fetchall()}

            cur.execute("SELECT client_id FROM dwh.dim_client WHERE est_courant = true")
            valid_clients = {r["client_id"] for r in cur.fetchall()}

            cur.execute("SELECT commande_id, ligne_no FROM dwh.fait_ventes WHERE source = 'b2b'")
            existing_keys = {(r["commande_id"], r["ligne_no"]) for r in cur.fetchall()}

    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    order_line_counter: dict[str, int] = defaultdict(int)
    now_dt = datetime.now()

    for idx, row in enumerate(raw_rows, start=1):
        raw_payload = {k: v for k, v in dict(row).items() if k != "raw_payload"}
        order_id = str(row.get("order_id") or "").strip()
        order_line_counter[order_id] += 1
        ligne_no = order_line_counter[order_id]

        # Contrôle des champs obligatoires (EF-07 / DEF-01)
        mandatory = ["order_id", "created_at", "customer_id", "status", "sku", "qty", "unit_price"]
        missing = [f for f in mandatory if not str(row.get(f) or "").strip()]
        if missing:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Champ obligatoire manquant : {', '.join(missing)}",
                "code_regle": "EF-07",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle doublon (RG-19)
        if (order_id, ligne_no) in existing_keys:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Ligne en doublon pour {order_id} ligne {ligne_no}",
                "code_regle": "RG-19",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Validation date ISO 8601 et date future (RG-20 / DEF-09)
        created_str = str(row["created_at"]).strip()
        parsed_dt = None
        for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                parsed_dt = datetime.strptime(created_str, fmt)
                break
            except ValueError:
                continue

        if not parsed_dt or parsed_dt > now_dt:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Date invalide ou future : {created_str}",
                "code_regle": "RG-20",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Conversion numérique et validation des bornes (RG-10 / DEF-07 / DEF-08)
        try:
            qty = float(str(row["qty"]).strip())
            unit_price = float(str(row["unit_price"]).strip())
            discount_frac = float(str(row.get("discount") or "0").strip() or "0")
        except ValueError:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": "Format numérique invalide sur quantité, prix ou remise",
                "code_regle": "RG-21",
                "contenu": json.dumps(raw_payload),
            })
            continue

        if qty <= 0 or unit_price < 0:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Quantité non positive ({qty}) ou prix négatif ({unit_price})",
                "code_regle": "RG-10",
                "contenu": json.dumps(raw_payload),
            })
            continue

        if discount_frac < 0.0 or discount_frac > 1.0:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Remise fraction hors bornes [0; 1] : {discount_frac}",
                "code_regle": "RG-10",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle référence SKU (RG-03 / DEF-06)
        clean_sku = str(row["sku"]).strip().upper()
        if clean_sku not in valid_products_lookup:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"SKU inconnu dans le référentiel : {clean_sku}",
                "code_regle": "RG-03",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle client (RG-02 / DEF-12)
        client_id = str(row["customer_id"]).strip()
        if client_id not in valid_clients:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Client B2B inconnu : {client_id}",
                "code_regle": "RG-02",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Les commandes PENDING ne sont pas des ventes finalisées dans fait_ventes
        raw_status = str(row["status"]).strip().upper()
        if raw_status == "PENDING":
            continue
        statut = "VALIDE" if raw_status == "CONFIRMED" else "ANNULE"

        valid_rows.append({
            "lot_id": lot_id,
            "commande_id": order_id,
            "ligne_no": ligne_no,
            "date_vente": parsed_dt,
            "date_sk": int(parsed_dt.strftime("%Y%m%d")),
            "produit_id": valid_products_lookup[clean_sku],
            "client_id": client_id,
            "quantite": qty,
            "prix_unitaire": unit_price,
            "remise_pct": round(discount_frac * 100.0, 2),
            "statut": statut,
        })

    if rejected_rows:
        insert_rejets = """
            INSERT INTO audit.rejet (lot_id, ligne_source, motif, code_regle, contenu)
            VALUES (%(lot_id)s, %(ligne_source)s, %(motif)s, %(code_regle)s, %(contenu)s)
        """
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(insert_rejets, rejected_rows)

    return valid_rows, rejected_rows
