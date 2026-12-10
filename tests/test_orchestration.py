import logging
import subprocess

import pytest

from src.orchestration import dbt_runner, flows


def test_run_dbt_raises_on_nonzero_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = subprocess.CompletedProcess([], 1, "1 of 3 tests failed", "")
    monkeypatch.setattr(dbt_runner.subprocess, "run", lambda *args, **kwargs: fake)

    with pytest.raises(RuntimeError, match="1 of 3 tests failed"):
        dbt_runner._run_dbt("test")


def test_run_dbt_raises_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="dbt", timeout=dbt_runner.DBT_TIMEOUT_SEC)

    monkeypatch.setattr(dbt_runner.subprocess, "run", timeout)

    with pytest.raises(RuntimeError, match="délai"):
        dbt_runner._run_dbt("run")


def test_pipeline_raises_before_dbt_when_ingestion_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    steps: list[str] = []

    monkeypatch.setattr(flows, "get_run_logger", lambda: logging.getLogger("test"))
    monkeypatch.setattr(flows, "load_references_task", lambda _: {})
    monkeypatch.setattr(
        flows,
        "ingest_caisse_task",
        lambda _: (_ for _ in ()).throw(RuntimeError("fichier absent")),
    )
    monkeypatch.setattr(flows, "ingest_b2b_task", lambda _: {})
    monkeypatch.setattr(flows, "ingest_stock_task", lambda _: {})
    monkeypatch.setattr(flows, "ensure_indexes_task", lambda: steps.append("index") or {})
    monkeypatch.setattr(flows, "run_dbt_task", lambda: steps.append("dbt") or {})
    monkeypatch.setattr(flows, "stock_summary_task", lambda: steps.append("stock") or {})
    monkeypatch.setattr(flows, "test_dbt_task", lambda: steps.append("tests") or {})

    with pytest.raises(RuntimeError, match="caisse"):
        flows.distribplus_pipeline.fn(inbox_dir="/tmp/inbox", run_bi=False)

    assert steps == []


def test_pipeline_skips_bi_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(flows, "get_run_logger", lambda: logging.getLogger("test"))
    monkeypatch.setattr(flows, "load_references_task", lambda _: {"produits": 1})
    monkeypatch.setattr(flows, "ingest_caisse_task", lambda _: {"source": "caisse"})
    monkeypatch.setattr(flows, "ingest_b2b_task", lambda _: {"source": "b2b"})
    monkeypatch.setattr(flows, "ingest_stock_task", lambda _: {"source": "stock"})
    monkeypatch.setattr(flows, "ensure_indexes_task", lambda: {"statut": "applique"})
    monkeypatch.setattr(flows, "run_dbt_task", lambda: {"sortie": "ok"})
    monkeypatch.setattr(flows, "stock_summary_task", lambda: {"lignes": 1})
    monkeypatch.setattr(flows, "test_dbt_task", lambda: {"sortie": "PASS=1"})
    monkeypatch.setattr(flows, "provision_bi_task", pytest.fail)

    result = flows.distribplus_pipeline.fn(inbox_dir="/tmp/inbox", run_bi=False)

    assert result["metabase"] is None
    assert set(result["sources"]) == {"caisse", "b2b", "stock"}
