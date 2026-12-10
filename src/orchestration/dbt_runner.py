"""
Exécution des transformations dbt Core du projet
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.config import settings

DBT_PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt"
DBT_TIMEOUT_SEC = 1800


def dbt_env() -> dict[str, str]:
    """Construit l'environnement des connexions dbt à partir des settings"""
    env = os.environ.copy()
    env.update(
        {
            "POSTGRES_HOST": settings.postgres_host,
            "POSTGRES_PORT": str(settings.postgres_port),
            "POSTGRES_DB": settings.postgres_db,
            "POSTGRES_USER": settings.postgres_user,
            "POSTGRES_PASSWORD": settings.postgres_password,
        }
    )
    return env


def _dbt_executable() -> str:
    """Résout le binaire dbt de l'environnement Python courant"""
    candidate = Path(sys.executable).with_name("dbt")
    return str(candidate) if candidate.exists() else "dbt"


def _run_dbt(command: str, select: str | None = None) -> dict[str, Any]:
    """Exécute une commande dbt et retourne sa sortie"""
    args = [
        _dbt_executable(),
        command,
        "--project-dir",
        str(DBT_PROJECT_DIR),
        "--profiles-dir",
        str(DBT_PROJECT_DIR),
    ]
    if select:
        args.extend(["--select", select])

    try:
        proc = subprocess.run(
            args,
            cwd=DBT_PROJECT_DIR.parent,
            env=dbt_env(),
            capture_output=True,
            text=True,
            check=False,
            timeout=DBT_TIMEOUT_SEC,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"dbt {command} a dépassé le délai de {DBT_TIMEOUT_SEC} secondes"
        ) from exc
    if proc.returncode != 0:
        details = "\n".join(
            part.strip()[-2000:] for part in (proc.stdout, proc.stderr) if part and part.strip()
        )
        raise RuntimeError(f"dbt {command} a échoué (code {proc.returncode}) :\n{details}")
    return {"commande": " ".join(args), "sortie": proc.stdout.strip()}


def run_dbt(select: str | None = None) -> dict[str, Any]:
    """Exécute les modèles dbt, éventuellement sur une sélection"""
    return _run_dbt("run", select)


def test_dbt(select: str | None = None) -> dict[str, Any]:
    """Exécute les tests dbt, éventuellement sur une sélection"""
    return _run_dbt("test", select)


def run_dbt_build(select: str | None = None) -> dict[str, Any]:
    """Exécute les modèles puis les tests dbt"""
    run = run_dbt(select)
    test = test_dbt(select)
    return {"run": run, "test": test}
