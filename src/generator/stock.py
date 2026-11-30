"""
Générateur du flux Export logiciel de stock (CSV, séparateur ',').
Produit les entrées initiales, réapprovisionnements, sorties liées aux ventes,
ajustements et inventaires, avec injection contrôlée des anomalies.
"""
from datetime import datetime, timedelta
import random
from typing import Any

from src.generator.defects import DefectRecorder


ADJUSTMENT_REASONS = [
    "Casse manutention",
    "Produit perime",
    "Ecart inventaire",
    "Regularisation comptage",
    "Avarie transport",
]


def generate_stock_movements(
    products: list[dict[str, Any]],
    lookup_stock: dict[str, str],
    lookup_caisse: dict[str, str],
    lookup_b2b: dict[str, str],
    caisse_sales: list[dict[str, Any]],
    b2b_orders: list[dict[str, Any]],
    defect_recorder: DefectRecorder,
    seed: int = 42,
    start_date: str = "2024-01-01",
    nb_days: int = 60,
) -> list[dict[str, Any]]:
    """
    Génère les mouvements de stock cohérents avec les ventes et injecte les défauts cibles.
    """
    rng = random.Random(seed + 200)
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")

    inv_caisse = {v: k for k, v in lookup_caisse.items()}
    inv_b2b = {v: k for k, v in lookup_b2b.items()}

    raw_movements: list[dict[str, Any]] = []
    mvt_counter = 1
    stock_levels: dict[str, int] = {}

    # Stock initial au premier jour pour les 500 produits
    # Certains produits ont un stock volontairement bas pour générer des ruptures (KPI-11)
    for idx, prod in enumerate(products):
        pid = prod["produit_id"]
        art_code = lookup_stock[pid]
        if idx % 25 == 0:
            init_qty = rng.randint(15, 40)
        else:
            init_qty = rng.randint(120, 450)

        stock_levels[pid] = init_qty
        raw_movements.append({
            "mvt_id": f"MVT-{start_dt.strftime('%Y%m%d')}-{mvt_counter:06d}",
            "date_mvt": start_date,
            "code_article": art_code,
            "type_mvt": "ENTREE",
            "quantite": init_qty,
            "entrepot": "ENT-01",
            "motif": "Stock initial",
            "ref_document": "INIT-2024",
        })
        mvt_counter += 1

    # Agrégation des sorties par date depuis les ventes valides/confirmées
    # Caisse (VALIDE)
    for r in caisse_sales:
        if r.get("statut") != "VALIDE":
            continue
        raw_ref = str(r.get("ref_produit_caisse") or "").strip().upper()
        pid = inv_caisse.get(raw_ref)
        if not pid:
            continue

        try:
            qty = int(float(str(r.get("quantite", "0")).replace(",", ".")))
            sale_dt = datetime.strptime(str(r.get("date_vente", "")).strip(), "%d/%m/%Y %H:%M")
        except (ValueError, TypeError):
            continue

        if qty <= 0:
            continue

        date_str = sale_dt.strftime("%Y-%m-%d")
        art_code = lookup_stock[pid]
        current_stock = stock_levels.get(pid, 0)

        # Réapprovisionnement automatique si le stock devient bas (sauf sur une minorité pour garder des ruptures)
        if current_stock < qty + 20 and (hash(pid) % 15 != 0):
            restock_qty = rng.randint(150, 350)
            stock_levels[pid] = current_stock + restock_qty
            raw_movements.append({
                "mvt_id": f"MVT-{sale_dt.strftime('%Y%m%d')}-{mvt_counter:06d}",
                "date_mvt": date_str,
                "code_article": art_code,
                "type_mvt": "ENTREE",
                "quantite": restock_qty,
                "entrepot": "ENT-01",
                "motif": "Reapprovisionnement fournisseur",
                "ref_document": f"REC-{sale_dt.strftime('%Y%m%d')}-{mvt_counter:04d}",
            })
            mvt_counter += 1

        if stock_levels.get(pid, 0) >= qty:
            stock_levels[pid] -= qty
            raw_movements.append({
                "mvt_id": f"MVT-{sale_dt.strftime('%Y%m%d')}-{mvt_counter:06d}",
                "date_mvt": date_str,
                "code_article": art_code,
                "type_mvt": "SORTIE",
                "quantite": qty,
                "entrepot": "ENT-01",
                "motif": "",
                "ref_document": r["ticket_id"],
            })
            mvt_counter += 1

    # B2B (CONFIRMED)
    for order in b2b_orders:
        if order.get("status") != "CONFIRMED":
            continue
        try:
            order_dt = datetime.strptime(order["created_at"], "%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, TypeError):
            continue

        date_str = order_dt.strftime("%Y-%m-%d")
        for line in order.get("lines", []):
            sku = str(line.get("sku") or "").strip().upper()
            pid = inv_b2b.get(sku)
            if not pid:
                continue

            qty_raw = line.get("qty")
            if qty_raw is None or not isinstance(qty_raw, (int, float)) or qty_raw <= 0:
                continue
            qty = int(qty_raw)
            art_code = lookup_stock[pid]
            current_stock = stock_levels.get(pid, 0)

            if current_stock < qty + 30 and (hash(pid) % 15 != 0):
                restock_qty = rng.randint(200, 450)
                stock_levels[pid] = current_stock + restock_qty
                raw_movements.append({
                    "mvt_id": f"MVT-{order_dt.strftime('%Y%m%d')}-{mvt_counter:06d}",
                    "date_mvt": date_str,
                    "code_article": art_code,
                    "type_mvt": "ENTREE",
                    "quantite": restock_qty,
                    "entrepot": "ENT-01",
                    "motif": "Reapprovisionnement fournisseur",
                    "ref_document": f"REC-{order_dt.strftime('%Y%m%d')}-{mvt_counter:04d}",
                })
                mvt_counter += 1

            if stock_levels.get(pid, 0) >= qty:
                stock_levels[pid] -= qty
                raw_movements.append({
                    "mvt_id": f"MVT-{order_dt.strftime('%Y%m%d')}-{mvt_counter:06d}",
                    "date_mvt": date_str,
                    "code_article": art_code,
                    "type_mvt": "SORTIE",
                    "quantite": qty,
                    "entrepot": "ENT-01",
                    "motif": "",
                    "ref_document": order["order_id"],
                })
                mvt_counter += 1

    # Ajustements périodiques
    for day in range(7, nb_days, 7):
        adj_dt = start_dt + timedelta(days=day)
        date_str = adj_dt.strftime("%Y-%m-%d")
        for _ in range(rng.randint(3, 8)):
            prod = rng.choice(products)
            pid = prod["produit_id"]
            art_code = lookup_stock[pid]
            adj_qty = rng.choice([-5, -3, -2, -1, 2, 4])
            if stock_levels.get(pid, 0) + adj_qty >= 0:
                stock_levels[pid] += adj_qty
                raw_movements.append({
                    "mvt_id": f"MVT-{adj_dt.strftime('%Y%m%d')}-{mvt_counter:06d}",
                    "date_mvt": date_str,
                    "code_article": art_code,
                    "type_mvt": "AJUSTEMENT",
                    "quantite": adj_qty,
                    "entrepot": "ENT-01",
                    "motif": rng.choice(ADJUSTMENT_REASONS),
                    "ref_document": "",
                })
                mvt_counter += 1

    # Tri chronologique des mouvements avant injection des défauts
    raw_movements.sort(key=lambda m: (m["date_mvt"], m["mvt_id"]))

    # Injection des défauts qualité sur le flux stock
    final_rows: list[dict[str, Any]] = []
    line_index = 1

    for m in raw_movements:
        row = dict(m)

        # DEF-01 : Champ obligatoire vide (1%)
        if rng.random() < 0.01:
            field = rng.choice(["code_article", "date_mvt", "quantite"])
            old_val = row[field]
            row[field] = ""
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-01",
                regle_visee="EF-07",
                champ=field,
                valeur_initiale=str(old_val),
                valeur_alteree="",
                description="Champ obligatoire manquant sur mouvement stock",
            )

        # DEF-03 : Date invalide ou format mixte (0.5%)
        elif rng.random() < 0.005:
            old_val = row["date_mvt"]
            bad_date = rng.choice(["2024/99/01", "date_invalide", "15-02-2024"])
            row["date_mvt"] = bad_date
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-03",
                regle_visee="RG-20",
                champ="date_mvt",
                valeur_initiale=str(old_val),
                valeur_alteree=bad_date,
                description="Format de date invalide sur mouvement stock",
            )

        # DEF-05 : Casse et espaces parasites (0.5%)
        elif rng.random() < 0.005 and row["code_article"]:
            old_val = row["code_article"]
            bad_ref = f"  {old_val.lower()} "
            row["code_article"] = bad_ref
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-05",
                regle_visee="EF-09",
                champ="code_article",
                valeur_initiale=str(old_val),
                valeur_alteree=bad_ref,
                description="Casse et espaces parasites sur code article",
            )

        # DEF-06 : Référence article inconnue (1.5%)
        elif rng.random() < 0.015:
            old_val = row["code_article"]
            orphan_art = f"ART-99{rng.randint(100, 999)}"
            row["code_article"] = orphan_art
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-06",
                regle_visee="RG-03",
                champ="code_article",
                valeur_initiale=str(old_val),
                valeur_alteree=orphan_art,
                description="Code article inexistant dans le referentiel",
            )

        # DEF-11 : Ajustement sans motif (RG-16)
        elif row["type_mvt"] == "AJUSTEMENT" and rng.random() < 0.25:
            old_val = row["motif"]
            row["motif"] = ""
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-11",
                regle_visee="RG-16",
                champ="motif",
                valeur_initiale=str(old_val),
                valeur_alteree="",
                description="Ajustement de stock sans motif",
            )

        # DEF-10 : Sortie excessive menant à un stock négatif (0.2%, RG-13)
        elif row["type_mvt"] == "SORTIE" and rng.random() < 0.002:
            old_val = row["quantite"]
            excess_qty = 9999
            row["quantite"] = excess_qty
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-10",
                regle_visee="RG-13",
                champ="quantite",
                valeur_initiale=str(old_val),
                valeur_alteree=str(excess_qty),
                description="Mouvement menant a un stock negatif",
            )

        final_rows.append(row)
        line_index += 1

        # DEF-02 : Ligne dupliquée (0.5%)
        if rng.random() < 0.005:
            final_rows.append(dict(row))
            defect_recorder.record(
                flux="stock",
                ligne=line_index,
                type_defaut="DEF-02",
                regle_visee="RG-19",
                champ="mvt_id",
                valeur_initiale="unique",
                valeur_alteree=str(row["mvt_id"]),
                description="Mouvement de stock duplique (meme mvt_id)",
            )
            line_index += 1

    return final_rows
