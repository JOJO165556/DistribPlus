"""
Provisionnement idempotent de la source et des tableaux de bord Metabase
"""

from __future__ import annotations

import uuid
from typing import Any

from src.bi.catalog import build_cards, build_dashboards
from src.bi.client import DEFAULT_TIMEOUT_SEC, MetabaseClient, authenticate, wait_for_metabase
from src.bi.specs import COLLECTION_NAME, DATABASE_NAME, CardSpec, DashboardSpec
from src.config import settings


def ensure_postgres_database(client: MetabaseClient) -> int:
    """Enregistre la base PostgreSQL dans Metabase et synchronise le schéma"""
    dbs = client.request("GET", "/api/database").get("data", [])

    for db in dbs:
        details = db.get("details") or {}
        if db.get("engine") == "postgres" and details.get("dbname") == settings.postgres_db:
            client.request("POST", f"/api/database/{db['id']}/sync_schema")
            return db["id"]

    created = client.request(
        "POST",
        "/api/database",
        {
            "engine": "postgres",
            "name": DATABASE_NAME,
            "details": {
                "host": settings.metabase_pg_host,
                "port": settings.metabase_pg_port,
                "dbname": settings.postgres_db,
                "user": settings.postgres_user,
                "password": settings.postgres_password,
                "ssl": False,
                "schema-filters-type": "inclusion",
                "schema-filters-patterns": "dwh,audit",
            },
            "is_full_sync": True,
        },
    )
    db_id = created["id"]
    client.request("POST", f"/api/database/{db_id}/sync_schema")
    return db_id


def ensure_collection(client: MetabaseClient, name: str) -> int:
    """Crée ou récupère une collection Metabase par son nom"""
    collections = client.request("GET", "/api/collection")
    for col in collections:
        if col.get("name") == name and not col.get("archived"):
            return col["id"]
    created = client.request("POST", "/api/collection", {"name": name})
    return created["id"]


def _template_tags_payload(spec: CardSpec) -> dict[str, Any]:
    """Construit le bloc template-tags avec des identifiants stables"""
    tags: dict[str, Any] = {}
    for tag in spec.template_tags:
        tag_id = uuid.uuid5(uuid.NAMESPACE_URL, f"distribplus:{spec.key}:{tag.name}")
        tags[tag.name] = {
            "id": str(tag_id),
            "name": tag.name,
            "display-name": tag.display_name,
            "type": tag.type,
        }
    return tags


def upsert_native_card(
    client: MetabaseClient,
    collection_id: int,
    db_id: int,
    spec: CardSpec,
) -> int:
    """Crée ou met à jour une question SQL native dans la collection"""
    items = client.request(
        "GET", f"/api/collection/{collection_id}/items?models=card&limit=200"
    ).get("data", [])
    existing_id = next((it["id"] for it in items if it.get("name") == spec.name), None)

    payload = {
        "name": spec.name,
        "description": spec.description,
        "collection_id": collection_id,
        "display": spec.display,
        "visualization_settings": spec.visualization_settings,
        "dataset_query": {
            "type": "native",
            "native": {
                "query": spec.sql,
                "template-tags": _template_tags_payload(spec),
            },
            "database": db_id,
        },
    }

    if existing_id:
        client.request("PUT", f"/api/card/{existing_id}", payload)
        return existing_id

    created = client.request("POST", "/api/card", payload)
    return created["id"]


def _filter_parameters(card_ids: dict[str, int]) -> list[dict[str, Any]]:
    """Paramètres de filtre du dashboard Ventes"""
    return [
        {
            "id": "f_periode",
            "name": "Période",
            "slug": "periode",
            "type": "string/=",
            "sectionId": "string",
            "isMultiSelect": True,
            "values_source_type": "card",
            "values_source_config": {
                "card_id": card_ids["filter_periodes"],
                "value_field": ["field", "periode", {"base-type": "type/Text"}],
            },
        },
        {
            "id": "f_canal",
            "name": "Canal",
            "slug": "canal",
            "type": "string/=",
            "sectionId": "string",
            "isMultiSelect": True,
            "values_source_type": "card",
            "values_source_config": {
                "card_id": card_ids["filter_canaux"],
                "value_field": ["field", "canal", {"base-type": "type/Text"}],
            },
        },
    ]


def upsert_dashboard(
    client: MetabaseClient,
    collection_id: int,
    spec: DashboardSpec,
    card_ids: dict[str, int],
    cards_by_key: dict[str, CardSpec],
) -> int:
    """Crée ou met à jour un tableau de bord et ses cartes"""
    items = client.request(
        "GET", f"/api/collection/{collection_id}/items?models=dashboard&limit=200"
    ).get("data", [])
    existing = next((it for it in items if it.get("name") == spec.name), None)

    parameters = _filter_parameters(card_ids) if spec.filters else []
    if existing:
        dash_id = existing["id"]
        current = client.request("GET", f"/api/dashboard/{dash_id}")
        current_dashcards = {
            dc["card_id"]: dc for dc in current.get("dashcards", []) if dc.get("card_id")
        }
    else:
        dash_id = client.request(
            "POST",
            "/api/dashboard",
            {
                "name": spec.name,
                "description": spec.description,
                "collection_id": collection_id,
            },
        )["id"]
        current_dashcards = {}

    dashcards = []
    for idx, (card_key, row, col, size_x, size_y) in enumerate(spec.layout, start=1):
        card_id = card_ids[card_key]
        card_spec = cards_by_key[card_key]
        existing_dc = current_dashcards.get(card_id)

        mappings = []
        for tag in card_spec.template_tags:
            if tag.name in spec.filters:
                mappings.append(
                    {
                        "parameter_id": f"f_{tag.name}",
                        "card_id": card_id,
                        "target": ["variable", ["template-tag", tag.name]],
                    }
                )

        dashcards.append(
            {
                "id": existing_dc["id"] if existing_dc else -idx,
                "card_id": card_id,
                "row": row,
                "col": col,
                "size_x": size_x,
                "size_y": size_y,
                "parameter_mappings": mappings,
                "visualization_settings": (
                    existing_dc.get("visualization_settings", {}) if existing_dc else {}
                ),
            }
        )

    client.request(
        "PUT",
        f"/api/dashboard/{dash_id}",
        {
            "name": spec.name,
            "description": spec.description,
            "parameters": parameters,
            "dashcards": dashcards,
        },
    )
    return dash_id


# Provisionnement
def provision_bi(
    base_url: str | None = None,
    admin_email: str | None = None,
    admin_password: str | None = None,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
) -> dict[str, Any]:
    """Provisionne la source de données et les 3 tableaux de bord dans Metabase"""
    url = (base_url or settings.metabase_url).rstrip("/")
    email = admin_email or settings.metabase_admin_email
    password = admin_password or settings.metabase_admin_password

    if not password:
        raise RuntimeError(
            "METABASE_ADMIN_PASSWORD est requis. Ajoutez-le au fichier .env ou passez --password."
        )

    wait_for_metabase(url, timeout_sec=timeout_sec)
    client = MetabaseClient(url)
    authenticate(client, email, password)

    db_id = ensure_postgres_database(client)
    collection_id = ensure_collection(client, COLLECTION_NAME)

    card_specs = build_cards()
    card_ids = {
        spec.key: upsert_native_card(client, collection_id, db_id, spec) for spec in card_specs
    }
    cards_by_key = {spec.key: spec for spec in card_specs}

    dashboards: dict[str, str] = {}
    for dashboard_spec in build_dashboards():
        dash_id = upsert_dashboard(
            client,
            collection_id,
            dashboard_spec,
            card_ids,
            cards_by_key,
        )
        dashboards[dashboard_spec.key] = f"{url}/dashboard/{dash_id}"

    return {
        "database_id": db_id,
        "collection_id": collection_id,
        "dashboards": dashboards,
        "admin_email": email,
    }
