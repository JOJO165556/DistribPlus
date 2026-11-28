"""
Chargement des ventes caisse dans la table de faits analytique (dwh.fait_ventes).
Effectue la résolution dimensionnelle et le calcul des indicateurs financiers.
"""
from typing import Any
from src.database import get_connection


def load_valid_sales_to_dwh(
    valid_rows: list[dict[str, Any]],
    lot_id: int,
    nb_rejected: int,
) -> int:
    """
    Insère les enregistrements de vente validés dans dwh.fait_ventes et clôture le lot.
    """
    if not valid_rows:
        _close_lot(lot_id=lot_id, chargees=0, rejetees=nb_rejected)
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Récupération des surrogate keys et coûts standard des produits
            cur.execute(
                "SELECT produit_id, produit_sk, cout_standard FROM dwh.dim_produit WHERE est_courant = true"
            )
            prod_lookup = {r["produit_id"]: (r["produit_sk"], float(r["cout_standard"])) for r in cur.fetchall()}

            # Récupération des surrogate keys des clients
            cur.execute(
                "SELECT client_id, client_sk FROM dwh.dim_client WHERE est_courant = true"
            )
            client_lookup = {r["client_id"]: r["client_sk"] for r in cur.fetchall()}

    payload = []
    canal_sk = 1       # Caisse physique
    entrepot_sk = 1    # Entrepôt principal

    for r in valid_rows:
        pid = r["produit_id"]
        cid = r["client_id"]

        produit_sk, cout_unitaire = prod_lookup[pid]
        client_sk = client_lookup.get(cid, -1)

        quantite = r["quantite"]
        prix_unitaire = r["prix_unitaire"]
        remise_pct = r["remise_pct"]

        # Calcul du montant hors taxe et de la marge
        brut = quantite * prix_unitaire
        montant_ht = round(brut * (1.0 - (remise_pct / 100.0)), 2)
        cout_total = round(quantite * cout_unitaire, 2)
        marge = round(montant_ht - cout_total, 2)

        payload.append({
            "source": "caisse",
            "commande_id": r["ticket_id"],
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
