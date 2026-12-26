"""Fleet Intelligence Pipeline Run, on a schedule (#15).

    vehicle_types -> extract (one task per vehicle type, in parallel) -> store_snapshot
    -> load_inputs (Fleet and assumptions) -> dbt_build (models and data tests)

The same steps as the local `make build`, through the same functions
(`fleet_intelligence.pipeline` and `fleet_intelligence.warehouse`):

- FIPE Snapshots are dated by the day the run happens, never overwritten, and a retried run
  for the same day is harmless (ADR 0007).
- The synthetic Fleet is generated again only when the seed or the assumptions catalog
  change; a new FIPE Snapshot moves its prices, not its Vehicles.
- A failing dbt data test fails the run, and the agent keeps answering from the last run
  that succeeded.

Schedule: quarterly, at night (02:00 São Paulo on the 5th of January, April, July and
October), so a full crawl of the FIPE table stays off its busy hours. Set the environment
variable FLEET_PIPELINE_SCHEDULE (a cron expression) where the scheduler runs to change it.

Configuration (Airflow Variables, all optional):
- fipe_vehicle_types:    JSON list, default ["carros", "motos", "caminhoes"]
- fipe_brand_codes:      JSON object {vehicle type: [brand codes]} limiting the crawl,
                         default every brand of every type
- fipe_catalog_models:   true to crawl only the catalog's FIPE Models (a demo), default false
- fleet_seed:            the synthetic Fleet's seed, default 42
- fipe_staging_dir:      where intermediate extracts are written, default /tmp/fipe
- fleet_warehouse_path:  DuckDB file, default /tmp/fipe/fleet_intelligence.duckdb
"""

from __future__ import annotations

import os
from pathlib import Path

import pendulum
from airflow.decorators import dag, task
from airflow.models import Variable

SAO_PAULO = "America/Sao_Paulo"
SCHEDULE = os.environ.get("FLEET_PIPELINE_SCHEDULE", "0 2 5 1,4,7,10 *")


def _warehouse() -> Path:
    return Path(
        Variable.get("fleet_warehouse_path", default_var="/tmp/fipe/fleet_intelligence.duckdb")
    )


@dag(
    dag_id="fleet_intelligence",
    schedule=SCHEDULE,
    start_date=pendulum.datetime(2026, 1, 1, tz=SAO_PAULO),
    catchup=False,
    max_active_runs=1,  # DuckDB: one writing process at a time
    default_args={"retries": 2, "retry_delay": pendulum.duration(minutes=10)},
    tags=["fleet-intelligence", "fipe"],
)
def fleet_intelligence():
    @task
    def vehicle_types() -> list[str]:
        return Variable.get(
            "fipe_vehicle_types",
            default_var=["carros", "motos", "caminhoes"],
            deserialize_json=True,
        )

    @task
    def snapshot_date(data_interval_end=None) -> str:
        """The day this run happens, in São Paulo: the FIPE Snapshot's date."""
        return data_interval_end.in_timezone(SAO_PAULO).to_date_string()

    @task
    def extract(vehicle_type: str, date: str) -> str:
        from fleet_intelligence.assumptions import Assumptions
        from fleet_intelligence.pipeline import catalog_keywords, extract_vehicle_type

        brand_codes = Variable.get("fipe_brand_codes", default_var={}, deserialize_json=True)
        catalog_only = Variable.get(
            "fipe_catalog_models", default_var=False, deserialize_json=True
        )
        keywords = catalog_keywords(Assumptions.load()) if catalog_only else {}
        staging = Path(Variable.get("fipe_staging_dir", default_var="/tmp/fipe"))
        staging.mkdir(parents=True, exist_ok=True)

        prices = extract_vehicle_type(
            vehicle_type, brand_codes.get(vehicle_type), keywords.get(vehicle_type)
        )
        path = staging / f"{vehicle_type}_{date}.csv.gz"
        prices.to_csv(path, index=False)
        return str(path)

    @task
    def store_snapshot(paths: list[str], date: str) -> int:
        import pandas as pd

        from fleet_intelligence.pipeline import snapshot_scope
        from fleet_intelligence.pipeline import store_snapshot as store

        types = Variable.get(
            "fipe_vehicle_types",
            default_var=["carros", "motos", "caminhoes"],
            deserialize_json=True,
        )
        brand_codes = Variable.get("fipe_brand_codes", default_var={}, deserialize_json=True)
        catalog_only = Variable.get(
            "fipe_catalog_models", default_var=False, deserialize_json=True
        )
        scope = snapshot_scope({t: brand_codes.get(t) for t in types}, catalog_only)
        frames = [pd.read_csv(path, dtype={"codigo_fipe": str}) for path in paths]
        return store(_warehouse(), date, frames, scope)

    @task
    def load_inputs(stored_prices: int) -> str:
        """Fleet (kept unless seed or catalog changed) and assumptions; opens the run."""
        from fleet_intelligence.assumptions import Assumptions
        from fleet_intelligence.warehouse import load_inputs as load

        seed = int(Variable.get("fleet_seed", default_var=42))
        return load(_warehouse(), Assumptions.load(), seed=seed).run_id

    @task
    def dbt_build(run_id: str) -> None:
        """Models and data tests; a failing test fails the run."""
        from fleet_intelligence.warehouse import run_transform

        run_transform(_warehouse(), run_id)

    date = snapshot_date()
    paths = extract.partial(date=date).expand(vehicle_type=vehicle_types())
    dbt_build(load_inputs(store_snapshot(paths, date)))


fleet_intelligence()
