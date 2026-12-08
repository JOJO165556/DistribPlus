"""
Point d'entrée CLI du provisionnement Metabase.

Usage :
    python -m src.bi.metabase_setup
"""

from __future__ import annotations

import argparse
import json

from src.bi.client import DEFAULT_TIMEOUT_SEC
from src.bi.provisioning import provision_bi


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée CLI du provisionnement Metabase"""
    parser = argparse.ArgumentParser(
        description="Configure la source et les tableaux de bord Metabase."
    )
    parser.add_argument("--url", help="URL de Metabase (défaut : METABASE_URL)")
    parser.add_argument("--email", help="Email administrateur (défaut : METABASE_ADMIN_EMAIL)")
    parser.add_argument(
        "--password",
        help="Mot de passe administrateur (défaut : METABASE_ADMIN_PASSWORD)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SEC,
        help="Délai d'attente maximal de Metabase en secondes.",
    )
    args = parser.parse_args(argv)

    result = provision_bi(
        base_url=args.url,
        admin_email=args.email,
        admin_password=args.password,
        timeout_sec=args.timeout,
    )
    print("Provisionnement Metabase terminé :")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
