"""
Flux Prefect du pipeline DistribPlus
Enchaîne le chargement des référentiels, l'ingestion des trois sources,
les transformations dbt, les tests et le provisionnement Metabase
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

os.environ.setdefault("PREFECT_SERVER_EPHEMERAL_STARTUP_TIMEOUT_SECONDS", "60")
os.environ.setdefault("PREFECT_SERVER_ANALYTICS_ENABLED", "false")

from prefect import flow, task
from prefect.logging import get_run_logger

from src.bi.provisioning import provision_bi
from src.config import settings
from src.loading.maintenance import ensure_performance_indexes
from src.loading.reference import load_all_references
from src.loading.stock_daily import stock_quality_summary
from src.orchestration.dbt_runner import run_dbt, test_dbt
from src.pipeline_all import run_b2b_pipeline, run_caisse_flow, run_stock_pipeline


@task(name="index-performance")
def ensure_indexes_task() -> dict[str, str]:
    """Applique les index analytiques de façon idempotente"""
    return ensure_performance_indexes()


@task(name="chargement-referentiels", retries=2, retry_delay_seconds=5)
def load_references_task(inbox_dir: str) -> dict[str, int]:
    """Charge les produits, clients, correspondances et la grille tarifaire"""
    return load_all_references(Path(inbox_dir))


@task(name="ingestion-caisse", retries=1, retry_delay_seconds=10)
def ingest_caisse_task(file_path: str) -> dict[str, Any]:
    """Ingère et valide le flux caisse"""
    return run_caisse_flow(Path(file_path))


@task(name="ingestion-b2b", retries=1, retry_delay_seconds=10)
def ingest_b2b_task(file_path: str) -> dict[str, Any]:
    """Ingère et valide le flux Portail B2B"""
    return run_b2b_pipeline(Path(file_path))


@task(name="ingestion-stock", retries=1, retry_delay_seconds=10)
def ingest_stock_task(file_path: str) -> dict[str, Any]:
    """Ingère et valide le flux Export Stock"""
    return run_stock_pipeline(Path(file_path))


@task(name="transformations-dbt", retries=1, retry_delay_seconds=10)
def run_dbt_task() -> dict[str, Any]:
    """Exécute l'ensemble des modèles dbt"""
    return run_dbt()


@task(name="synthese-stock", retries=1, retry_delay_seconds=10)
def stock_summary_task() -> dict[str, Any]:
    """Retourne la synthèse des indicateurs de stock"""
    return stock_quality_summary()


@task(name="tests-dbt")
def test_dbt_task() -> dict[str, Any]:
    """Exécute les tests de qualité des modèles dbt"""
    return test_dbt()


@task(name="provisionnement-metabase", retries=2, retry_delay_seconds=15)
def provision_bi_task() -> dict[str, Any]:
    """Configure la source et les tableaux de bord Metabase"""
    return provision_bi()


@flow(name="distribplus-pipeline", log_prints=True)
def distribplus_pipeline(
    inbox_dir: str = str(settings.data_inbox),
    run_bi: bool = True,
) -> dict[str, Any]:
    """Exécute le pipeline DistribPlus de bout en bout"""
    logger = get_run_logger()
    inbox = Path(inbox_dir)

    references = load_references_task(inbox_dir)

    sources = (
        ("caisse", ingest_caisse_task, inbox / "ventes_caisse.csv"),
        ("b2b", ingest_b2b_task, inbox / "commandes_b2b.json"),
        ("stock", ingest_stock_task, inbox / "mouvements_stock.csv"),
    )
    results: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for name, ingest_task, file_path in sources:
        try:
            results[name] = ingest_task(str(file_path))
        except Exception as exc:
            errors[name] = str(exc)
            logger.exception("Échec de l'ingestion %s", name)

    indexes = ensure_indexes_task()
    transformations = run_dbt_task()
    stock = stock_summary_task()
    tests = test_dbt_task()

    bi_result: dict[str, Any] | None = None
    if run_bi:
        bi_result = provision_bi_task()

    if errors:
        raise RuntimeError(f"Flux en échec : {errors}")

    return {
        "references": references,
        "index": indexes,
        "sources": results,
        "stock": stock,
        "dbt": transformations["sortie"][-1000:],
        "tests_dbt": tests["sortie"],
        "metabase": bi_result,
    }


if __name__ == "__main__":
    distribplus_pipeline()
