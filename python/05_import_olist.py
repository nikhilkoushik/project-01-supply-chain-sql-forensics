"""Load the historical Olist snapshot."""

import argparse
import json
import sys

from pathlib import Path

import psycopg


PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from engine.ingestion import ingest_olist


def main():

    parser = argparse.ArgumentParser(
        description="Transactional Olist ingestion"
    )

    parser.add_argument(
        "--source-dir",
        type=Path,
        default=PROJECT_ROOT / "data : olist",
    )

    args = parser.parse_args()

    with psycopg.connect(
        dbname="supply_chain_forensics_ingest",
        host="/tmp",
        port=5432,
    ) as connection:

        result = ingest_olist(
            connection,
            args.source_dir,
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":

    main()
