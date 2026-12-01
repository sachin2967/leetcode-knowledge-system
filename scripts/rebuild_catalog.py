"""Rebuild the serving catalog from the versioned curated seeds."""

from pathlib import Path

from src.data.catalog import load_seed, write_json, write_sqlite
from src.data.models import CURATED_CATALOG_VERSION, SERVING_CATALOG_VERSION
from src.data.validation import load_taxonomy_ids

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    taxonomy = load_taxonomy_ids(ROOT / "docs/CONCEPT_TAXONOMY.md")
    sample = ROOT / "data/sample"
    version = SERVING_CATALOG_VERSION
    problems = (
        *load_seed(sample / "problems_seed.psv", taxonomy),
        *load_seed(
            sample / f"problems_additions_{CURATED_CATALOG_VERSION}.psv", taxonomy
        ),
        *load_seed(sample / f"problems_metadata_{version}.psv", taxonomy),
    )
    write_sqlite(
        sample / f"catalog_{version}.sqlite3", problems, taxonomy, version=version
    )
    write_json(sample / f"catalog_{version}.json", problems, taxonomy, version=version)
    print(f"Rebuilt serving catalog {version} with {len(problems)} problems")


if __name__ == "__main__":
    main()
