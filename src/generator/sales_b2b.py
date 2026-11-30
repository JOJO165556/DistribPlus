"""
Générateur du flux Portail B2B (JSON).
Produit des commandes structurées avec lignes imbriquées, statuts et anomalies contrôlées.
"""
from datetime import datetime, timedelta
import random
from typing import Any

from src.generator.defects import DefectRecorder


def generate_b2b_orders(
    products: list[dict[str, Any]],
    clients: list[dict[str, Any]],
    lookup_b2b: dict[str, str],
    pricing_grid: list[dict[str, Any]],
    defect_recorder: DefectRecorder,
    seed: int = 42,
    start_date: str = "2024-01-01",
    nb_days: int = 60,
    avg_orders_per_day: int = 60,
) -> list[dict[str, Any]]:
    """
    Génère les commandes B2B au format JSON et journalise les défauts injectés.
    """
    rng = random.Random(seed + 100)
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")

    orders: list[dict[str, Any]] = []
    order_counter = 1
    line_index = 1

    product_keys = list(lookup_b2b.keys())
    product_map = {p["produit_id"]: p for p in products}

    def get_discount_fraction(cat: str, qty: int) -> float:
        for tier in pricing_grid:
            if tier["categorie_client"] == cat:
                p_min = tier["palier_min"]
                p_max = tier["palier_max"]
                if qty >= p_min and (p_max is None or qty <= p_max):
                    return round(tier["remise_pct"] / 100.0, 4)
        return 0.0

    for day in range(nb_days):
        day_date = start_dt + timedelta(days=day)
        if day_date.weekday() == 6:
            continue

        nb_orders = max(10, int(rng.gauss(avg_orders_per_day, 10)))

        for _ in range(nb_orders):
            order_id = f"B2B-{day_date.strftime('%Y')}-{order_counter:06d}"
            order_counter += 1

            heure = rng.randint(8, 19)
            minute = rng.randint(0, 59)
            seconde = rng.randint(0, 59)
            created_dt = day_date.replace(hour=heure, minute=minute, second=seconde)
            created_at = created_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

            client = rng.choice(clients)
            customer_id = client["client_id"]
            customer_name = client["raison_sociale"]
            customer_cat = client["categorie"]

            # Statut : CONFIRMED (88%), PENDING (7%), CANCELLED (5%)
            status = rng.choices(
                ["CONFIRMED", "PENDING", "CANCELLED"],
                weights=[88, 7, 5],
            )[0]

            # Injection DEF-09 (date future) au niveau commande (0.1%)
            if rng.random() < 0.001:
                old_dt = created_at
                created_at = "2030-10-15T10:00:00Z"
                defect_recorder.record(
                    flux="b2b",
                    ligne=line_index,
                    type_defaut="DEF-09",
                    regle_visee="RG-20",
                    champ="created_at",
                    valeur_initiale=old_dt,
                    valeur_alteree=created_at,
                    description="Date de commande B2B dans le futur",
                )

            # Injection DEF-12 (client inconnu) au niveau commande (1%)
            elif rng.random() < 0.01:
                old_cid = customer_id
                customer_id = f"CLI-99{rng.randint(10, 99)}"
                defect_recorder.record(
                    flux="b2b",
                    ligne=line_index,
                    type_defaut="DEF-12",
                    regle_visee="RG-02",
                    champ="customer.id",
                    valeur_initiale=old_cid,
                    valeur_alteree=customer_id,
                    description="Client B2B inconnu du referentiel",
                )

            nb_lines = rng.randint(1, 8)
            order_lines: list[dict[str, Any]] = []

            for _ in range(nb_lines):
                pid = rng.choice(product_keys)
                prod = product_map[pid]
                sku = lookup_b2b[pid]
                qty: Any = rng.choices([5, 10, 15, 25, 50, 80], weights=[25, 30, 20, 15, 7, 3])[0]
                unit_price: Any = float(prod["prix_base"])
                discount: Any = get_discount_fraction(customer_cat, qty)

                line_obj: dict[str, Any] = {
                    "sku": sku,
                    "qty": qty,
                    "unit_price": unit_price,
                    "discount": discount,
                }

                # Injection DEF-01 (champ obligatoire vide) (1%)
                if rng.random() < 0.01:
                    field = rng.choice(["sku", "qty"])
                    old_val = line_obj[field]
                    line_obj[field] = "" if field == "sku" else None
                    defect_recorder.record(
                        flux="b2b",
                        ligne=line_index,
                        type_defaut="DEF-01",
                        regle_visee="EF-07",
                        champ=field,
                        valeur_initiale=str(old_val),
                        valeur_alteree="",
                        description="Champ obligatoire manquant sur ligne B2B",
                    )

                # Injection DEF-06 (SKU sans correspondance) (1.5%)
                elif rng.random() < 0.015:
                    old_sku = line_obj["sku"]
                    orphan_sku = f"SKU-99{rng.randint(1, 9)}-Z"
                    line_obj["sku"] = orphan_sku
                    defect_recorder.record(
                        flux="b2b",
                        ligne=line_index,
                        type_defaut="DEF-06",
                        regle_visee="RG-03",
                        champ="sku",
                        valeur_initiale=str(old_sku),
                        valeur_alteree=orphan_sku,
                        description="SKU inexistant dans le referentiel",
                    )

                # Injection DEF-07 (quantité <= 0 ou prix négatif) (0.3%)
                elif rng.random() < 0.003:
                    if rng.random() < 0.5:
                        old_q = line_obj["qty"]
                        line_obj["qty"] = rng.choice([0, -5])
                        defect_recorder.record(
                            flux="b2b",
                            ligne=line_index,
                            type_defaut="DEF-07",
                            regle_visee="RG-10",
                            champ="qty",
                            valeur_initiale=str(old_q),
                            valeur_alteree=str(line_obj["qty"]),
                            description="Quantite B2B negative ou nulle",
                        )
                    else:
                        old_p = line_obj["unit_price"]
                        line_obj["unit_price"] = -1200.0
                        defect_recorder.record(
                            flux="b2b",
                            ligne=line_index,
                            type_defaut="DEF-07",
                            regle_visee="RG-10",
                            champ="unit_price",
                            valeur_initiale=str(old_p),
                            valeur_alteree="-1200.0",
                            description="Prix unitaire B2B negatif",
                        )

                # Injection DEF-08 (remise hors bornes [0, 1]) (0.2%)
                elif rng.random() < 0.002:
                    old_d = line_obj["discount"]
                    line_obj["discount"] = rng.choice([1.5, -0.1])
                    defect_recorder.record(
                        flux="b2b",
                        ligne=line_index,
                        type_defaut="DEF-08",
                        regle_visee="RG-10",
                        champ="discount",
                        valeur_initiale=str(old_d),
                        valeur_alteree=str(line_obj["discount"]),
                        description="Remise B2B hors bornes [0; 1]",
                    )

                order_lines.append(line_obj)
                line_index += 1

            orders.append({
                "order_id": order_id,
                "created_at": created_at,
                "customer": {
                    "id": customer_id,
                    "name": customer_name,
                },
                "status": status,
                "lines": order_lines,
            })

    return orders
