"""Monthly FIPE price load.

Runs on day 5 of each month (the FIPE table is usually published in the first days),
extracts prices for each vehicle type in parallel and loads them into `tabela_fipe`.

Configuration (Airflow Variables, all optional):
- fipe_vehicle_types: JSON list, default ["carros", "motos", "caminhoes"]
- fipe_brand_codes:   JSON list of brand codes to limit the crawl, default all brands
- fipe_staging_dir:   where intermediate CSVs are written, default /tmp/fipe
Connection: `fipe_db` (any database SQLAlchemy supports: Postgres, SQL Server, ...).
"""

from __future__ import annotations

from pathlib import Path

import pendulum
from airflow.decorators import dag, task
from airflow.models import Variable

DB_CONN_ID = "fipe_db"


@dag(
    schedule="0 3 5 * *",
    start_date=pendulum.datetime(2024, 1, 1, tz="America/Sao_Paulo"),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": pendulum.duration(minutes=10)},
    tags=["fipe"],
)
def fipe_prices():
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
    def load(path: str) -> int:
        import pandas as pd
        from airflow.hooks.base import BaseHook
        from sqlalchemy import create_engine

        from fipe_pipeline.load import load_prices

        df = pd.read_csv(path)
        engine = create_engine(BaseHook.get_connection(DB_CONN_ID).get_uri())
        return load_prices(df, engine)

    load.expand(path=extract.expand(vehicle_type=vehicle_types()))


fipe_prices()
