"""
Chargement des référentiels maîtres dans l'entrepôt
Peuple les tables de dimensions initiales et de correspondances
"""

import csv
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from src.database import get_connection

SCD2_TABLES = {"dwh.dim_produit", "dwh.dim_client"}
IDENTIFIER_PATTERN = re.compile(r"^[a-z_][a-z0-9_]*$")


def _validate_identifier(value: str) -> str:
    """Refuse tout identifiant SQL qui ne respecte pas le format attendu"""
    if not IDENTIFIER_PATTERN.match(value):
        raise ValueError(f"Identifiant SQL invalide : {value!r}")
    return value


def _upsert_scd2_dimension(
    rows: list[dict[str, Any]],
    table: str,
    bk_col: str,
    sk_col: str,
    attr_cols: list[str],
    row_mapper: Any,
) -> int:
    """
    Applique un chargement SCD Type 2 idempotent sur une dimension.
    Clôture la version courante si les attributs suivis changent à une nouvelle date d'effet.
    """
    if table not in SCD2_TABLES:
        raise ValueError(f"Table SCD2 non autorisée : {table!r}")
    for column in [bk_col, sk_col, *attr_cols]:
        _validate_identifier(column)

    sorted_rows = sorted(rows, key=lambda r: (r[bk_col], r["date_effet"]))
    processed = 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT {sk_col}, {bk_col}, {', '.join(attr_cols)}, date_debut "
                f"FROM {table} WHERE est_courant = true"
            )
            current_by_bk = {r[bk_col]: r for r in cur.fetchall()}

            cur.execute(f"SELECT {bk_col}, date_debut FROM {table}")
            existing_versions = {(r[bk_col], r["date_debut"]) for r in cur.fetchall()}

            for raw in sorted_rows:
                mapped = row_mapper(raw)
                bk = mapped[bk_col]
                eff_date = date.fromisoformat(mapped["date_effet"])

                if (bk, eff_date) in existing_versions:
                    continue

                current = current_by_bk.get(bk)
                if current is None:
                    cols_sql = ", ".join([bk_col] + attr_cols + ["date_debut", "est_courant"])
                    vals_sql = ", ".join(
                        [f"%({c})s" for c in [bk_col] + attr_cols]
                        + ["%(date_effet)s::date", "true"]
                    )
                    cur.execute(
                        f"INSERT INTO {table} ({cols_sql}) VALUES ({vals_sql}) RETURNING {sk_col}",
                        mapped,
                    )
                    new_sk = cur.fetchone()[sk_col]
                    current_by_bk[bk] = {
                        sk_col: new_sk,
                        bk_col: bk,
                        "date_debut": eff_date,
                        **{c: mapped[c] for c in attr_cols},
                    }
                    existing_versions.add((bk, eff_date))
                    processed += 1
                    continue

                changed = any(current[c] != mapped[c] for c in attr_cols)
                if changed and eff_date > current["date_debut"]:
                    close_date = eff_date - timedelta(days=1)
                    cur.execute(
                        f"UPDATE {table} SET date_fin = %s, est_courant = false "
                        f"WHERE {sk_col} = %s",
                        (close_date, current[sk_col]),
                    )
                    cols_sql = ", ".join([bk_col] + attr_cols + ["date_debut", "est_courant"])
                    vals_sql = ", ".join(
                        [f"%({c})s" for c in [bk_col] + attr_cols]
                        + ["%(date_effet)s::date", "true"]
                    )
                    cur.execute(
                        f"INSERT INTO {table} ({cols_sql}) VALUES ({vals_sql}) RETURNING {sk_col}",
                        mapped,
                    )
                    new_sk = cur.fetchone()[sk_col]
                    current_by_bk[bk] = {
                        sk_col: new_sk,
                        bk_col: bk,
                        "date_debut": eff_date,
                        **{c: mapped[c] for c in attr_cols},
                    }
                    existing_versions.add((bk, eff_date))
                    processed += 1

    return processed


def load_products_master(file_path: Path) -> int:
    """Charge les produits maîtres dans dwh.dim_produit (SCD Type 2)"""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    def map_product(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "produit_id": r["produit_id"],
            "libelle": r["libelle"],
            "categorie": r["categorie"],
            "cout_standard": Decimal(str(r["cout_standard"])).quantize(Decimal("0.01")),
            "prix_base": Decimal(str(r["prix_base"])).quantize(Decimal("0.01")),
            "date_effet": r["date_effet"],
        }

    return _upsert_scd2_dimension(
        rows=rows,
        table="dwh.dim_produit",
        bk_col="produit_id",
        sk_col="produit_sk",
        attr_cols=["libelle", "categorie", "cout_standard", "prix_base"],
        row_mapper=map_product,
    )


def load_clients_master(file_path: Path) -> int:
    """Charge les clients maîtres dans dwh.dim_client (SCD Type 2)"""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    def map_client(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "client_id": r["client_id"],
            "raison_sociale": r["raison_sociale"],
            "categorie_client": r["categorie"],
            "date_effet": r["date_effet"],
        }

    return _upsert_scd2_dimension(
        rows=rows,
        table="dwh.dim_client",
        bk_col="client_id",
        sk_col="client_sk",
        attr_cols=["raison_sociale", "categorie_client"],
        row_mapper=map_client,
    )


def load_mappings(file_path: Path) -> int:
    """Charge la table des correspondances externes dans ref.ref_externe"""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    query = """
        INSERT INTO ref.ref_externe (type_entite, source, reference_externe, entite_id)
        VALUES (%(type_entite)s, %(source)s, %(reference_externe)s, %(entite_id)s)
        ON CONFLICT (type_entite, source, reference_externe)
        DO UPDATE SET entite_id = EXCLUDED.entite_id
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(query, rows)
            count = len(rows)

    return count


def load_pricing_grid(file_path: Path) -> int:
    """Charge la grille tarifaire dans ref.grille_tarifaire"""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            rows.append(
                {
                    "categorie_client": r["categorie_client"],
                    "palier_min": int(r["palier_min"]),
                    "palier_max": int(r["palier_max"]) if r.get("palier_max") else None,
                    "remise_pct": float(r["remise_pct"]),
                }
            )

    truncate_query = "TRUNCATE TABLE ref.grille_tarifaire RESTART IDENTITY;"
    insert_query = """
        INSERT INTO ref.grille_tarifaire (categorie_client, palier_min, palier_max, remise_pct)
        VALUES (%(categorie_client)s, %(palier_min)s, %(palier_max)s, %(remise_pct)s)
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(truncate_query)
            cur.executemany(insert_query, rows)
            count = len(rows)

    return count


def load_all_references(inbox_dir: Path = Path("data/inbox")) -> dict[str, int]:
    """Exécute le chargement complet des tables de référence"""
    res_prod = load_products_master(inbox_dir / "produits_master.csv")
    res_cli = load_clients_master(inbox_dir / "clients_master.csv")
    res_map = load_mappings(inbox_dir / "correspondances_produits.csv")
    res_grid = load_pricing_grid(inbox_dir / "grille_tarifaire.csv")

    return {
        "produits_charges": res_prod,
        "clients_charges": res_cli,
        "correspondances_chargees": res_map,
        "grille_chargee": res_grid,
    }


if __name__ == "__main__":
    results = load_all_references()
    print("Chargement des référentiels terminé avec succès :", results)
