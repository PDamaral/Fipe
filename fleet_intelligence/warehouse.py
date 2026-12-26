"""Build the DuckDB warehouse: load the Fleet and the assumptions, then run dbt (ADR 0004)."""

from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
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


@dataclass(frozen=True)
class LoadedRun:
    """A Pipeline Run whose inputs are loaded and that waits for dbt."""

    run_id: str
    plates: list[str]
    fleet_generated: bool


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
    a synthetic one is generated from `seed`, unless the warehouse already holds the one
    this seed and catalog generate. `history` is the Fleet's monthly operating history; an
    explicit Fleet without it has none. Returns the Fleet's plates.
    """
    run = load_inputs(path, assumptions, fleet, history, implements, seed)
    run_transform(path, run.run_id)
    return run.plates


def load_inputs(
    path: str | Path,
    assumptions: Assumptions,
    fleet: list[dict] | None = None,
    history: list[dict] | None = None,
    implements: list[dict] | None = None,
    seed: int = 42,
) -> LoadedRun:
    """First step of a Pipeline Run: load the Fleet and the assumptions, and open the run.

    Like a real fleet, the synthetic one stays the same from one FIPE Snapshot to the next:
    only its prices move. It is generated again only when the seed or the catalog change, so
    plates and Operational Events keep meaning the same Vehicles.
    """
    import duckdb

    run_id = str(uuid.uuid4())
    fingerprint = assumptions.fingerprint()
    con = duckdb.connect(str(path))
    try:
        snapshot = latest_snapshot(con)
        if snapshot is None:
            raise RuntimeError("The warehouse has no FIPE Snapshot yet: crawl FIPE first.")
        synthetic = fleet is None
        generated = True
        if synthetic and _fleet_is_current(con, seed, fingerprint):
            generated = False
            plates = [
                plate for (plate,) in
                con.execute("select plate from fleet_vehicles order by rowid").fetchall()
            ]
        else:
            if synthetic:
                fleet = generate_fleet(snapshot.prices, snapshot.date, assumptions, seed)
                history = generate_history(fleet, snapshot.date, assumptions, seed)
                implements = generate_implements(fleet, snapshot.date, assumptions, seed)
            plates = _load_fleet(con, fleet, history, implements)
            _record_fleet_generation(con, seed if synthetic else None, fingerprint)
        ensure_tables(con)  # Operational Events survive every rebuild
        _replace_table(  # what-if overrides live only in a scenario's copy
            con,
            "vehicle_overrides",
            pd.DataFrame({"plate": pd.Series(dtype="string"), "km_per_month": pd.Series(dtype="float64")}),
        )
        _load_assumptions(con, assumptions)
        _start_pipeline_run(
            con,
            run_id=run_id,
            fleet="synthetic" if synthetic else "provided",
            seed=seed if synthetic else None,
            assumptions_hash=fingerprint,
            fipe_snapshot_date=snapshot.date,
            fleet_generated=generated,
        )
    finally:
        con.close()
    return LoadedRun(run_id=run_id, plates=plates, fleet_generated=generated)


def run_transform(path: str | Path, run_id: str) -> None:
    """Second step of a Pipeline Run: `dbt build` (models and data tests). A failing data
    test fails the run, and answers keep naming the last run that succeeded."""
    try:
        run_dbt(path)
    except Exception:
        _finish_pipeline_run(path, run_id, "failed")
        raise
    _finish_pipeline_run(path, run_id, "succeeded")


def _fleet_is_current(con, seed: int, fingerprint: str) -> bool:
    """Whether the warehouse holds the synthetic Fleet this seed and catalog generate."""
    if not _has_table(con, "fleet_generation"):
        return False
    row = con.execute("select seed, assumptions_hash from fleet_generation").fetchone()
    return row is not None and row[0] == seed and row[1] == fingerprint


def _record_fleet_generation(con, seed: int | None, fingerprint: str) -> None:
    """What the loaded Fleet was generated from; a provided Fleet (seed None) never matches."""
    _replace_table(
        con,
        "fleet_generation",
        pd.DataFrame(
            {"seed": pd.Series([seed], dtype="Int64"), "assumptions_hash": [fingerprint]}
        ),
    )


def _has_table(con, name: str) -> bool:
    return con.execute(
        "select count(*) from information_schema.tables where table_name = ?", [name]
    ).fetchone()[0] > 0


def _load_fleet(con, fleet, history, implements) -> list[str]:
    vehicles = pd.DataFrame(fleet)
    _replace_table(con, "fleet_vehicles", vehicles)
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
    return vehicles["plate"].tolist()


def _load_assumptions(con, assumptions: Assumptions) -> None:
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
    # Warehouses built before #15 lack it: null there means "not recorded".
    con.execute("alter table pipeline_runs add column if not exists fleet_generated boolean")


def _start_pipeline_run(con, **run) -> None:
    _ensure_pipeline_runs(con)
    con.execute(
        """
        insert into pipeline_runs (run_id, started_at, finished_at, status, fleet, seed,
                                   assumptions_hash, fipe_snapshot_date, fleet_generated)
        values (?, ?, null, 'running', ?, ?, ?, ?, ?)
        """,
        [run["run_id"], _now(), run["fleet"], run["seed"], run["assumptions_hash"],
         run["fipe_snapshot_date"], run["fleet_generated"]],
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
