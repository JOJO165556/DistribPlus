"""
Chargement des ventes caisse dans la table de faits analytique (dwh.fait_ventes).
Effectue la résolution dimensionnelle et le calcul des indicateurs financiers.
"""
from collections import defaultdict
from datetime import date
from typing import Any
from src.database import get_connection


def _resolve_scd2_row(versions: list[dict[str, Any]], target_date: date) -> dict[str, Any]:
    """Retourne la version SCD2 active à target_date, ou la version courante par défaut."""
    for v in versions:
        if v["date_debut"] <= target_date and (v["date_fin"] is None or target_date <= v["date_fin"]):
            return v
    for v in versions:
        if v["est_courant"]:
            return v
    return versions[-1]


def load_valid_sales_to_dwh(
    valid_rows: list[dict[str, Any]],
    lot_id: int,
    nb_rejected: int,
    source: str = "caisse",
    canal_sk: int = 1,
    cmd_key: str = "ticket_id",
) -> int:
    """
    Insère les enregistrements de vente validés dans dwh.fait_ventes et clôture le lot.
    """
    if not valid_rows:
        _close_lot(lot_id=lot_id, chargees=0, rejetees=nb_rejected)
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Récupération de toutes les versions SCD2 des produits et clients
            cur.execute(
                "SELECT produit_id, produit_sk, cout_standard, date_debut, date_fin, est_courant "
                "FROM dwh.dim_produit ORDER BY date_debut ASC"
            )
            prod_versions: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in cur.fetchall():
                prod_versions[r["produit_id"]].append(r)

            cur.execute(
                "SELECT client_id, client_sk, date_debut, date_fin, est_courant "
                "FROM dwh.dim_client ORDER BY date_debut ASC"
            )
            client_versions: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in cur.fetchall():
                client_versions[r["client_id"]].append(r)

    payload = []
    entrepot_sk = 1    # Entrepôt principal

    for r in valid_rows:
        pid = r["produit_id"]
        cid = r["client_id"]
        sale_date = r["date_vente"].date()

        prod_ver = _resolve_scd2_row(prod_versions[pid], sale_date)
        produit_sk = prod_ver["produit_sk"]
        cout_unitaire = float(prod_ver["cout_standard"])

        if cid in client_versions:
            client_sk = _resolve_scd2_row(client_versions[cid], sale_date)["client_sk"]
        else:
            client_sk = -1

        quantite = r["quantite"]
        prix_unitaire = r["prix_unitaire"]
        remise_pct = r["remise_pct"]

        # Calcul du montant hors taxe et de la marge
        brut = quantite * prix_unitaire
        montant_ht = round(brut * (1.0 - (remise_pct / 100.0)), 2)
        cout_total = round(quantite * cout_unitaire, 2)
        marge = round(montant_ht - cout_total, 2)

        payload.append({
            "source": source,
            "commande_id": r[cmd_key],
            "ligne_no": r["ligne_no"],
            "date_sk": r["date_sk"],
            "produit_sk": produit_sk,
            "client_sk": client_sk,
            "canal_sk": canal_sk,
            "entrepot_sk": entrepot_sk,
            "quantite": quantite,
            "prix_unitaire": prix_unitaire,
            "remise_pct": remise_pct,
            "cout_unitaire": cout_unitaire,
            "montant_ht": montant_ht,
            "marge": marge,
            "statut": r["statut"],
            "lot_id": lot_id,
        })

    insert_query = """
        INSERT INTO dwh.fait_ventes (
            source, commande_id, ligne_no, date_sk, produit_sk, client_sk,
            canal_sk, entrepot_sk, quantite, prix_unitaire, remise_pct,
            cout_unitaire, montant_ht, marge, statut, lot_id
        )
        VALUES (
            %(source)s, %(commande_id)s, %(ligne_no)s, %(date_sk)s, %(produit_sk)s, %(client_sk)s,
            %(canal_sk)s, %(entrepot_sk)s, %(quantite)s, %(prix_unitaire)s, %(remise_pct)s,
            %(cout_unitaire)s, %(montant_ht)s, %(marge)s, %(statut)s, %(lot_id)s
        )
        ON CONFLICT (source, commande_id, ligne_no) DO NOTHING
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(insert_query, payload)
            nb_inserted = len(payload)

    _close_lot(lot_id=lot_id, chargees=nb_inserted, rejetees=nb_rejected)
    return nb_inserted


def _close_lot(lot_id: int, chargees: int, rejetees: int) -> None:
    """Met à jour les compteurs et le statut final du lot dans la table d'audit."""
    statut_final = "CHARGE" if rejetees == 0 else "A_REVOIR"
    query = """
        UPDATE audit.lot_import
        SET fin = now(),
            statut = %s,
            chargees = %s,
            rejetees = %s
        WHERE lot_id = %s
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (statut_final, chargees, rejetees, lot_id))
