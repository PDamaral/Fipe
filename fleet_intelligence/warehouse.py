"""Build the DuckDB warehouse: load the Fleet and the assumptions, then run dbt (ADR 0004)."""

from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

from fipe_pipeline.snapshots import latest_snapshot
from fleet_intelligence.assumptions import Assumptions, catalog_entries
from fleet_intelligence.events import ensure_tables
from fleet_intelligence.fleet import generate_fleet, generate_history, generate_implements

HISTORY_COLUMNS = {
    "plate": "string",
    "month": "string",
    "km": "float64",
    "fuel_liters": "float64",
    "fuel_cost": "float64",
    "preventive_cost": "float64",
    "corrective_cost": "float64",
    "tire_cost": "float64",
    "downtime_days": "float64",
    "odometer_km": "float64",
}
IMPLEMENT_COLUMNS = {
    "implement_id": "string",
    "plate": "string",
    "implement_type": "string",
    "installed_year": "int64",
}
IMPLEMENT_ASSUMPTION_COLUMNS = {
    "implement_type": "string",
    "label": "string",
    "new_price": "float64",
    "useful_life_years": "int64",
    "maintenance_rate": "float64",
    "maintenance_growth_per_year": "float64",
    "transfer_cost": "float64",
    "resale_factor": "float64",
}
DEFAULT_WAREHOUSE = Path(os.environ.get("FLEET_WAREHOUSE_PATH", "data/fleet_intelligence.duckdb"))
DBT_PROJECT = Path(__file__).resolve().parent.parent / "transform"


def build(
    path: str | Path,
    assumptions: Assumptions,
    fleet: list[dict] | None = None,
    history: list[dict] | None = None,
    implements: list[dict] | None = None,
    seed: int = 42,
) -> list[str]:
    """Load the Fleet and the assumptions into the warehouse and build every dbt model.

    The warehouse must already hold a complete FIPE Snapshot. Without an explicit `fleet`,
    a synthetic one is generated from `seed`. `history` is the Fleet's monthly operating
    history; an explicit Fleet without it has none. Returns the Fleet's plates.
    """
    import duckdb

    run_id = str(uuid.uuid4())
    con = duckdb.connect(str(path))
    try:
        snapshot = latest_snapshot(con)
        if snapshot is None:
            raise RuntimeError("The warehouse has no FIPE Snapshot yet: crawl FIPE first.")
        synthetic = fleet is None
        if synthetic:
            fleet = generate_fleet(snapshot.prices, snapshot.date, assumptions, seed)
            history = generate_history(fleet, snapshot.date, assumptions, seed)
            implements = generate_implements(fleet, snapshot.date, assumptions, seed)
        vehicles = pd.DataFrame(fleet)
        _replace_table(con, "fleet_vehicles", vehicles)
        ensure_tables(con)  # Operational Events survive every rebuild
        _replace_table(  # what-if overrides live only in a scenario's copy
            con,
            "vehicle_overrides",
            pd.DataFrame({"plate": pd.Series(dtype="string"), "km_per_month": pd.Series(dtype="float64")}),
        )
        _replace_table(
            con, "vehicle_monthly_history", pd.DataFrame(history or [], columns=list(HISTORY_COLUMNS)).astype(HISTORY_COLUMNS)
        )
        _replace_table(
            con,
            "fleet_implements",
            pd.DataFrame(implements or [], columns=list(IMPLEMENT_COLUMNS)).astype(
                IMPLEMENT_COLUMNS
            ),
        )
        _replace_table(con, "class_assumptions", _class_table(assumptions))
        _replace_table(
            con,
            "assumption_sources",
            pd.DataFrame(
                catalog_entries(assumptions),
                columns=["entry", "scope", "name", "value", "source"],
            ).astype("string"),
        )
        _replace_table(
            con,
            "implement_assumptions",
            pd.DataFrame(
                [i.as_row() for i in assumptions.implements.values()],
                columns=list(IMPLEMENT_ASSUMPTION_COLUMNS),
            ).astype(IMPLEMENT_ASSUMPTION_COLUMNS),
        )
        _replace_table(
            con,
            "fuel_prices",
            pd.DataFrame(
                [{"fuel": fuel, "price": price} for fuel, price in assumptions.fuel_prices.items()]
            ),
        )
        _replace_table(
            con,
            "global_assumptions",
            pd.DataFrame(
                [
                    {
                        "discount_rate": assumptions.discount_rate,
                        "max_horizon_years": assumptions.max_horizon_years,
                    }
                ]
            ),
        )
        _start_pipeline_run(
            con,
            run_id=run_id,
            fleet="synthetic" if synthetic else "provided",
            seed=seed if synthetic else None,
            assumptions_hash=assumptions.fingerprint(),
            fipe_snapshot_date=snapshot.date,
        )
    finally:
        con.close()

    try:
        run_dbt(path)
    except Exception:
        _finish_pipeline_run(path, run_id, "failed")
        raise
    _finish_pipeline_run(path, run_id, "succeeded")
    return vehicles["plate"].tolist()


def _ensure_pipeline_runs(con) -> None:
    """Every build is a Pipeline Run, appended and kept: the record of what each answer is
    based on (story 42)."""
    con.execute(
        """
        create table if not exists pipeline_runs (
            run_id varchar primary key,
            started_at timestamp not null,
            finished_at timestamp,
            status varchar not null,
            fleet varchar not null,
            seed integer,
            assumptions_hash varchar not null,
            fipe_snapshot_date varchar not null
        )
        """
    )


def _start_pipeline_run(con, **run) -> None:
    _ensure_pipeline_runs(con)
    con.execute(
        "insert into pipeline_runs values (?, ?, null, 'running', ?, ?, ?, ?)",
        [run["run_id"], _now(), run["fleet"], run["seed"], run["assumptions_hash"],
         run["fipe_snapshot_date"]],
    )


def _finish_pipeline_run(path: str | Path, run_id: str, status: str) -> None:
    import duckdb

    con = duckdb.connect(str(path))
    try:
        con.execute(
            "update pipeline_runs set status = ?, finished_at = ? where run_id = ?",
            [status, _now(), run_id],
        )
    finally:
        con.close()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(tzinfo=None)


@contextmanager
def connect(path: str | Path) -> Iterator:
    """Read-only connection to a built warehouse."""
    import duckdb

    con = duckdb.connect(str(path), read_only=True)
    try:
        yield con
    finally:
        con.close()


@contextmanager
def connect_for_writing(path: str | Path) -> Iterator:
    """Read-write connection, for the Operational Event tools only (ADR 0005)."""
    import duckdb

    con = duckdb.connect(str(path))
    try:
        ensure_tables(con)
        yield con
    finally:
        con.close()


def _class_table(assumptions: Assumptions) -> pd.DataFrame:
    return pd.DataFrame([c.as_row() for c in assumptions.classes.values()])


def _replace_table(con, name: str, frame: pd.DataFrame) -> None:
    con.register("_frame", frame)
    try:
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _frame")
    finally:
        con.unregister("_frame")


def run_dbt(path: str | Path) -> None:
    """Run `dbt build` (models and data tests) on a warehouse, in its own process.

    dbt-duckdb keeps its connection open for the life of the process, which would lock the
    warehouse file against the read-only connections the tools open afterwards.
    """
    command = [
        sys.executable, "-c", "from dbt.cli.main import cli; cli()",
        "build",
        "--project-dir", str(DBT_PROJECT),
        "--profiles-dir", str(DBT_PROJECT),
    ]
    env = {**os.environ, "FLEET_WAREHOUSE_PATH": str(Path(path).resolve())}
    result = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"dbt build failed:\n{result.stdout[-4000:]}{result.stderr[-2000:]}")
