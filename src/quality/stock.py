"""
Module de contrôle qualité et de normalisation pour le flux Stock.
Vérifie les champs obligatoires, doublons, références, motifs d'ajustement et stocks négatifs.
"""
from collections import defaultdict
from datetime import datetime
import json
from typing import Any

from src.database import get_connection


VALID_MVT_TYPES = {"ENTREE", "SORTIE", "AJUSTEMENT", "INVENTAIRE"}


def validate_and_clean_stock_batch(
    lot_id: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Valide les mouvements bruts du lot dans staging.stock_raw.
    Retourne (lignes_valides, lignes_rejetees, corrections_appliquees).
    """
    fetch_query = """
        SELECT staging_id, mvt_id, date_mvt, code_article, type_mvt,
               quantite, entrepot, motif, ref_document
        FROM staging.stock_raw
        WHERE lot_id = %s
        ORDER BY staging_id ASC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(fetch_query, (lot_id,))
            raw_rows = cur.fetchall()

            cur.execute(
                "SELECT reference_externe, entite_id FROM ref.ref_externe WHERE source = 'stock' AND type_entite = 'PRODUIT'"
            )
            valid_products_lookup = {r["reference_externe"].upper(): r["entite_id"] for r in cur.fetchall()}

            cur.execute("SELECT entrepot_id, entrepot_sk FROM dwh.dim_entrepot")
            valid_warehouses = {r["entrepot_id"]: r["entrepot_sk"] for r in cur.fetchall()}

            cur.execute("SELECT mvt_id FROM dwh.fait_mouvement_stock")
            existing_mvt_ids = {r["mvt_id"] for r in cur.fetchall()}

    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    corrections: list[dict[str, Any]] = []
    seen_mvt_ids: set[str] = set()
    running_stock: dict[str, int] = defaultdict(int)
    now_dt = datetime.now()

    for idx, row in enumerate(raw_rows, start=1):
        raw_payload = dict(row)

        # Contrôle des champs obligatoires (EF-07 / DEF-01)
        mandatory = ["mvt_id", "date_mvt", "code_article", "type_mvt", "quantite", "entrepot"]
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

        mvt_id = str(row["mvt_id"]).strip()

        # Contrôle doublon (RG-19 / DEF-02)
        if mvt_id in seen_mvt_ids or mvt_id in existing_mvt_ids:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Mouvement en doublon : {mvt_id}",
                "code_regle": "RG-19",
                "contenu": json.dumps(raw_payload),
            })
            continue
        seen_mvt_ids.add(mvt_id)

        # Validation date (RG-20 / DEF-03)
        date_str = str(row["date_mvt"]).strip()
        parsed_dt = None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                parsed_dt = datetime.strptime(date_str, fmt)
                break
            except ValueError:
                continue

        if not parsed_dt or parsed_dt > now_dt:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Date de mouvement invalide ou future : {date_str}",
                "code_regle": "RG-20",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Validation type mouvement et quantité
        type_mvt = str(row["type_mvt"]).strip().upper()
        if type_mvt not in VALID_MVT_TYPES:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Type de mouvement invalide : {type_mvt}",
                "code_regle": "RG-15",
                "contenu": json.dumps(raw_payload),
            })
            continue

        try:
            quantite = int(float(str(row["quantite"]).strip()))
        except ValueError:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Quantité non entière : {row['quantite']}",
                "code_regle": "RG-21",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Motif obligatoire sur ajustement (RG-16 / DEF-11)
        motif = str(row.get("motif") or "").strip()
        if type_mvt == "AJUSTEMENT" and not motif:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": "Ajustement de stock sans motif",
                "code_regle": "RG-16",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Nettoyage code article (EF-09 / DEF-05)
        raw_art = str(row["code_article"])
        clean_art = raw_art.strip().upper()
        if clean_art != raw_art:
            corrections.append({
                "lot_id": lot_id,
                "champ": "code_article",
                "valeur_avant": raw_art,
                "valeur_apres": clean_art,
                "code_regle": "EF-09",
            })

        # Contrôle référence article (RG-03 / DEF-06)
        if clean_art not in valid_products_lookup:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Code article inconnu dans les correspondances : {clean_art}",
                "code_regle": "RG-03",
                "contenu": json.dumps(raw_payload),
            })
            continue

        produit_id = valid_products_lookup[clean_art]
        entrepot_id = str(row["entrepot"]).strip().upper()
        if entrepot_id not in valid_warehouses:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Entrepôt inconnu : {entrepot_id}",
                "code_regle": "RG-15",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle de cohérence du solde de stock (RG-13 / DEF-10)
        delta = -quantite if type_mvt == "SORTIE" else quantite
        if type_mvt == "INVENTAIRE":
            running_stock[produit_id] = quantite
        elif running_stock[produit_id] + delta < 0:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(idx),
                "motif": f"Mouvement menant à un stock négatif ({running_stock[produit_id] + delta}) pour {produit_id}",
                "code_regle": "RG-13",
                "contenu": json.dumps(raw_payload),
            })
            continue
        else:
            running_stock[produit_id] += delta

        valid_rows.append({
            "lot_id": lot_id,
            "mvt_id": mvt_id,
            "date_mvt": parsed_dt,
            "date_sk": int(parsed_dt.strftime("%Y%m%d")),
            "produit_id": produit_id,
            "entrepot_sk": valid_warehouses[entrepot_id],
            "type_mvt": type_mvt,
            "quantite": quantite,
            "motif": motif or None,
            "ref_document": str(row.get("ref_document") or "").strip() or None,
        })

    with get_connection() as conn:
        with conn.cursor() as cur:
            if rejected_rows:
                cur.executemany(
                    "INSERT INTO audit.rejet (lot_id, ligne_source, motif, code_regle, contenu) "
                    "VALUES (%(lot_id)s, %(ligne_source)s, %(motif)s, %(code_regle)s, %(contenu)s)",
                    rejected_rows,
                )
            if corrections:
                cur.executemany(
                    "INSERT INTO audit.correction (lot_id, champ, valeur_avant, valeur_apres, code_regle) "
                    "VALUES (%(lot_id)s, %(champ)s, %(valeur_avant)s, %(valeur_apres)s, %(code_regle)s)",
                    corrections,
                )

    return valid_rows, rejected_rows, corrections
