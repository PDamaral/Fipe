"""A small warehouse for CI's explicit dbt step: the catalog's FIPE Models (one per Vehicle
Class) and the seed-42 synthetic Fleet, loaded and ready for `dbt build`.

    python -m tests.fixture_warehouse ci.duckdb
    FLEET_WAREHOUSE_PATH=ci.duckdb dbt build --project-dir transform --profiles-dir transform
"""

from __future__ import annotations

import sys
from pathlib import Path


def main(path: str) -> None:
    import duckdb

    from fipe_pipeline.snapshots import write_snapshot
    from fleet_intelligence.assumptions import Assumptions
    from fleet_intelligence.warehouse import load_inputs
    from tests.test_tools import SNAPSHOT_DATE, catalog_snapshot

    catalog = Assumptions.load()
    Path(path).unlink(missing_ok=True)
    con = duckdb.connect(path)
    write_snapshot(
        con,
        SNAPSHOT_DATE,
        catalog_snapshot(catalog),
        scope="Partial FIPE crawl: CI fixture, one FIPE Model per Vehicle Class",
    )
    con.close()
    run = load_inputs(path, catalog, seed=42)
    print(f"Fixture warehouse {path}: {len(run.plates)} Vehicles, ready for dbt build.")


if __name__ == "__main__":
    main(sys.argv[1])
