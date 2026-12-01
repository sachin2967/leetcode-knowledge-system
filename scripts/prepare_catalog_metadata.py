"""Prepare a sanitized metadata seed from an owner-provided local CSV."""

import argparse
import csv
import json
from pathlib import Path

from src.data.catalog import read_json
from src.data.models import CURATED_CATALOG_VERSION
from src.data.practice_export import read_practice_export, write_metadata_seed
from src.data.validation import load_taxonomy_ids

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, required=True, help="Path relative to data/raw"
    )
    parser.add_argument(
        "--collected-at",
        required=True,
        help="ISO date on which the export was consulted",
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="New sanitized PSV path"
    )
    args = parser.parse_args()
    try:
        raw = (ROOT / "data/raw").resolve()
        source = (raw / args.source).resolve()
        if args.source.is_absolute() or args.source.drive or raw not in source.parents:
            raise ValueError("Source must be inside data/raw")
        taxonomy = load_taxonomy_ids(ROOT / "docs/CONCEPT_TAXONOMY.md")
        version = CURATED_CATALOG_VERSION
        curated = read_json(
            ROOT / f"data/sample/catalog_{version}.json", taxonomy, version=version
        )
        additions, audit = read_practice_export(
            source, curated, taxonomy, args.collected_at
        )
        write_metadata_seed(args.output, additions)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
