import argparse

from src.config import settings
from src.orchestration.flows import distribplus_pipeline

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exécute le pipeline DistribPlus de bout en bout")
    parser.add_argument(
        "--inbox", default=str(settings.data_inbox), help="Répertoire des fichiers source"
    )
    parser.add_argument("--no-bi", action="store_true", help="Ignore le provisionnement Metabase")
    args = parser.parse_args()
    distribplus_pipeline(inbox_dir=args.inbox, run_bi=not args.no_bi)
