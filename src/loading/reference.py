"""
Chargement des référentiels maîtres dans l'entrepôt.
Peuple les tables de dimensions initiales et de correspondances.
"""
import csv
from pathlib import Path
from typing import Any

from src.database import get_connection


def load_products_master(file_path: Path) -> int:
    """Charge les produits maîtres dans dwh.dim_produit."""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    query = """
        INSERT INTO dwh.dim_produit (
            produit_id, libelle, categorie, cout_standard, prix_base, date_debut, est_courant
        )
        SELECT 
            %(produit_id)s::varchar,
            %(libelle)s::varchar,
            %(categorie)s::varchar,
            %(cout_standard)s::numeric,
            %(prix_base)s::numeric,
            %(date_effet)s::date,
            true
        WHERE NOT EXISTS (
            SELECT 1 FROM dwh.dim_produit 
            WHERE produit_id = %(produit_id)s::varchar AND est_courant = true
        )
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(query, rows)
            count = len(rows)

    return count


def load_clients_master(file_path: Path) -> int:
    """Charge les clients maîtres dans dwh.dim_client."""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    query = """
        INSERT INTO dwh.dim_client (
            client_id, raison_sociale, categorie_client, date_debut, est_courant
        )
        SELECT 
            %(client_id)s::varchar,
            %(raison_sociale)s::varchar,
            %(categorie)s::varchar,
            %(date_effet)s::date,
            true
        WHERE NOT EXISTS (
            SELECT 1 FROM dwh.dim_client 
            WHERE client_id = %(client_id)s::varchar AND est_courant = true
        )
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(query, rows)
            count = len(rows)

    return count


def load_mappings(file_path: Path) -> int:
    """Charge la table des correspondances externes dans ref.ref_externe."""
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
    """Charge la grille tarifaire dans ref.grille_tarifaire."""
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            rows.append({
                "categorie_client": r["categorie_client"],
                "palier_min": int(r["palier_min"]),
                "palier_max": int(r["palier_max"]) if r.get("palier_max") else None,
                "remise_pct": float(r["remise_pct"]),
            })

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
    """Exécute le chargement complet des tables de référence."""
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
