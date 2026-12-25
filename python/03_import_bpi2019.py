import argparse
import json
import sys
from pathlib import Path

import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from engine.bpi_ingestion import ingest_bpi2019


def main():
    parser = argparse.ArgumentParser(
        description="Transactional BPI 2019 ingestion"
    )

    parser.add_argument(
        "--source-file",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    source_file = args.source_file

    if source_file is None:
        candidates = sorted(
            path
            for path in (
                PROJECT_ROOT / "data : bpi2019"
            ).rglob("*")
            if path.is_file()
            and path.suffix.lower() == ".xes"
        )

        if len(candidates) != 1:
            parser.error(
                "Specify the original XES file "
                "using --source-file"
            )

        source_file = candidates[0]

    with psycopg.connect(
        dbname="supply_chain_forensics_ingest",
        host="/tmp",
        port=5432,
    ) as connection:
        result = ingest_bpi2019(
            connection,
            source_file,
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
