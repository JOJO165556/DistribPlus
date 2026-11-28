"""
Module de contrôle qualité et de normalisation pour le flux Caisse.
Identifie les anomalies, enregistre les rejets et prépare les lignes valides.
"""
from datetime import datetime
import json
from typing import Any

from src.database import get_connection


def validate_and_clean_caisse_batch(
    lot_id: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Exécute les contrôles de qualité sur les enregistrements bruts du lot dans staging.caisse_raw.
    Retourne (lignes_valides, lignes_rejetees, corrections_appliquees).
    """
    fetch_query = """
        SELECT staging_id, ticket_id, ligne_no, date_vente, ref_produit_caisse,
               designation, client_code, quantite, prix_unitaire, remise_pct, statut
        FROM staging.caisse_raw
        WHERE lot_id = %s
        ORDER BY staging_id ASC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(fetch_query, (lot_id,))
            raw_rows = cur.fetchall()

            # Pré-chargement des référentiels pour validation en mémoire
            cur.execute(
                "SELECT reference_externe, entite_id FROM ref.ref_externe WHERE source = 'caisse' AND type_entite = 'PRODUIT'"
            )
            valid_products_lookup = {r["reference_externe"].upper(): r["entite_id"] for r in cur.fetchall()}

            cur.execute(
                "SELECT client_id, client_sk FROM dwh.dim_client WHERE est_courant = true"
            )
            valid_clients_lookup = {r["client_id"]: r["client_sk"] for r in cur.fetchall()}

            cur.execute(
                "SELECT commande_id, ligne_no FROM dwh.fait_ventes WHERE source = 'caisse'"
            )
            existing_ventes_keys = {(r["commande_id"], r["ligne_no"]) for r in cur.fetchall()}

    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    corrections: list[dict[str, Any]] = []

    seen_keys_in_lot: set[tuple[str, int]] = set()
    now_dt = datetime.now()

    for idx, row in enumerate(raw_rows, start=1):
        raw_payload = dict(row)
        line_num = idx

        # Contrôle des champs obligatoires (DEF-01 / EF-07)
        mandatory_fields = ["ticket_id", "ligne_no", "date_vente", "ref_produit_caisse", "quantite", "prix_unitaire", "statut"]
        missing = [f for f in mandatory_fields if not str(row.get(f) or "").strip()]
        if missing:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Champ obligatoire manquant : {', '.join(missing)}",
                "code_regle": "EF-07",
                "contenu": json.dumps(raw_payload),
            })
            continue

        ticket_id = str(row["ticket_id"]).strip()

        try:
            ligne_no = int(row["ligne_no"])
        except (ValueError, TypeError):
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": "Numéro de ligne non numérique",
                "code_regle": "EF-07",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle des doublons (DEF-02 / RG-19)
        cle_ligne = (ticket_id, ligne_no)
        if cle_ligne in seen_keys_in_lot or cle_ligne in existing_ventes_keys:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Ligne en doublon pour le ticket {ticket_id} et la ligne {ligne_no}",
                "code_regle": "RG-19",
                "contenu": json.dumps(raw_payload),
            })
            continue
        seen_keys_in_lot.add(cle_ligne)

        # Contrôle et conversion de la date (DEF-03 / RG-20)
        date_str = str(row["date_vente"]).strip()
        parsed_dt = None
        for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed_dt = datetime.strptime(date_str, fmt)
                break
            except ValueError:
                continue

        if not parsed_dt:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Format de date invalide : {date_str}",
                "code_regle": "RG-20",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle date future (DEF-09 / RG-20)
        if parsed_dt > now_dt:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Date de transaction future : {date_str}",
                "code_regle": "RG-20",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Normalisation des montants et séparateurs (DEF-04 / RG-21)
        raw_prix = str(row["prix_unitaire"]).strip().replace(" ", "").replace(",", ".")
        try:
            prix_unitaire = float(raw_prix)
        except ValueError:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Prix unitaire invalide : {row['prix_unitaire']}",
                "code_regle": "RG-21",
                "contenu": json.dumps(raw_payload),
            })
            continue

        raw_remise = str(row.get("remise_pct") or "0").strip().replace(" ", "").replace(",", ".")
        try:
            remise_pct = float(raw_remise) if raw_remise else 0.0
        except ValueError:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Taux de remise invalide : {row['remise_pct']}",
                "code_regle": "RG-21",
                "contenu": json.dumps(raw_payload),
            })
            continue

        try:
            quantite = float(str(row["quantite"]).strip().replace(",", "."))
        except ValueError:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Quantite invalide : {row['quantite']}",
                "code_regle": "RG-21",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Contrôle des bornes numériques (DEF-07 / DEF-08 / RG-10)
        if quantite <= 0 or prix_unitaire < 0:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Quantité non positive ({quantite}) ou prix négatif ({prix_unitaire})",
                "code_regle": "RG-10",
                "contenu": json.dumps(raw_payload),
            })
            continue

        if remise_pct < 0 or remise_pct > 100:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Remise en dehors de l'intervalle [0; 100] : {remise_pct}",
                "code_regle": "RG-10",
                "contenu": json.dumps(raw_payload),
            })
            continue

        # Nettoyage de la référence produit (DEF-05 / EF-09)
        raw_ref = str(row["ref_produit_caisse"])
        clean_ref = raw_ref.strip().upper()
        if clean_ref != raw_ref:
            corrections.append({
                "lot_id": lot_id,
                "champ": "ref_produit_caisse",
                "valeur_avant": raw_ref,
                "valeur_apres": clean_ref,
                "code_regle": "EF-09",
            })

        # Contrôle d'existence dans le référentiel produit (DEF-06 / RG-03)
        if clean_ref not in valid_products_lookup:
            rejected_rows.append({
                "lot_id": lot_id,
                "ligne_source": str(line_num),
                "motif": f"Référence produit non reconnue dans les correspondances : {clean_ref}",
                "code_regle": "RG-03",
                "contenu": json.dumps(raw_payload),
            })
            continue

        produit_id = valid_products_lookup[clean_ref]

        # Contrôle du client (DEF-12 / RG-02)
        raw_client = str(row.get("client_code") or "").strip()
        client_id_target = "INCONNU"
        if raw_client:
            if raw_client not in valid_clients_lookup:
                rejected_rows.append({
                    "lot_id": lot_id,
                    "ligne_source": str(line_num),
                    "motif": f"Code client inconnu dans le référentiel : {raw_client}",
                    "code_regle": "RG-02",
                    "contenu": json.dumps(raw_payload),
                })
                continue
            client_id_target = raw_client

        # Statut de la ligne
        statut = str(row.get("statut") or "VALIDE").strip().upper()
        if statut not in ("VALIDE", "ANNULE"):
            statut = "VALIDE"

        valid_rows.append({
            "lot_id": lot_id,
            "ticket_id": ticket_id,
            "ligne_no": ligne_no,
            "date_vente": parsed_dt,
            "date_sk": int(parsed_dt.strftime("%Y%m%d")),
            "ref_produit_caisse": clean_ref,
            "produit_id": produit_id,
            "client_id": client_id_target,
            "quantite": quantite,
            "prix_unitaire": prix_unitaire,
            "remise_pct": remise_pct,
            "statut": statut,
        })

    # Enregistrement des rejets et corrections dans les tables d'audit
    with get_connection() as conn:
        with conn.cursor() as cur:
            if rejected_rows:
                insert_rejets = """
                    INSERT INTO audit.rejet (lot_id, ligne_source, motif, code_regle, contenu)
                    VALUES (%(lot_id)s, %(ligne_source)s, %(motif)s, %(code_regle)s, %(contenu)s)
                """
                cur.executemany(insert_rejets, rejected_rows)

            if corrections:
                insert_corrections = """
                    INSERT INTO audit.correction (lot_id, champ, valeur_avant, valeur_apres, code_regle)
                    VALUES (%(lot_id)s, %(champ)s, %(valeur_avant)s, %(valeur_apres)s, %(code_regle)s)
                """
                cur.executemany(insert_corrections, corrections)

    return valid_rows, rejected_rows, corrections
