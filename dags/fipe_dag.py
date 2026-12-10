"""FIPE Snapshot crawl.

Crawls the full FIPE table (one extract task per vehicle type, in parallel) and stores the
result as one dated FIPE Snapshot in the DuckDB warehouse. Snapshots are never overwritten,
and a retried run for the same date is harmless (ADR 0007).

Configuration (Airflow Variables, all optional):
- fipe_vehicle_types:    JSON list, default ["carros", "motos", "caminhoes"]
- fipe_brand_codes:      JSON list of brand codes to limit the crawl, default all brands
- fipe_staging_dir:      where intermediate CSVs are written, default /tmp/fipe
- fleet_warehouse_path:  DuckDB file, default /tmp/fipe/fleet_intelligence.duckdb
"""

from __future__ import annotations

from pathlib import Path

import pendulum
from airflow.decorators import dag, task
from airflow.models import Variable


@dag(
    schedule="0 3 5 * *",
    start_date=pendulum.datetime(2024, 1, 1, tz="America/Sao_Paulo"),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": pendulum.duration(minutes=10)},
    tags=["fipe"],
)
def fipe_snapshot():
    @task
    def vehicle_types() -> list[str]:
        return Variable.get(
            "fipe_vehicle_types",
            default_var=["carros", "motos", "caminhoes"],
            deserialize_json=True,
        )

    @task
    def extract(vehicle_type: str, ds_nodash: str | None = None) -> str:
        from fipe_pipeline.client import FipeClient
        from fipe_pipeline.extract import extract_prices

        brand_codes = Variable.get("fipe_brand_codes", default_var=None, deserialize_json=True)
        staging = Path(Variable.get("fipe_staging_dir", default_var="/tmp/fipe"))
        staging.mkdir(parents=True, exist_ok=True)

        df = extract_prices(FipeClient(), vehicle_type, brand_codes=brand_codes)
        path = staging / f"{vehicle_type}_{ds_nodash}.csv.gz"
        df.to_csv(path, index=False)
        return str(path)

    @task
    def store(paths: list[str], ds: str | None = None) -> int:
        """One writer: DuckDB allows a single writing process at a time."""
        import duckdb
        import pandas as pd

        from fipe_pipeline.snapshots import write_snapshot

        warehouse = Path(
            Variable.get("fleet_warehouse_path", default_var="/tmp/fipe/fleet_intelligence.duckdb")
        )
        warehouse.parent.mkdir(parents=True, exist_ok=True)
        frames = [pd.read_csv(path, dtype={"codigo_fipe": str}) for path in paths]
        con = duckdb.connect(str(warehouse))
        try:
            return write_snapshot(con, ds, frames)
        finally:
            con.close()

    store(extract.expand(vehicle_type=vehicle_types()))


fipe_snapshot()
