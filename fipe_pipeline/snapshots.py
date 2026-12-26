"""Dated FIPE Snapshots: every crawl is kept, never overwritten.

A snapshot is the full FIPE table unless it records a scope: a crawl limited to some vehicle
types, brands or models says what it covered, so no answer reads it as the whole market.

Works with any DB-API connection that uses `?` placeholders (DuckDB, SQLite).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd

from fipe_pipeline.extract import COLUMNS

PRICES_TABLE = "fipe_prices"
SNAPSHOTS_TABLE = "fipe_snapshots"


@dataclass(frozen=True)
class Snapshot:
    date: str
    prices: pd.DataFrame
    scope: str | None = None  # None: the full FIPE table


def write_snapshot(
    con, snapshot_date: str, frames: Iterable[pd.DataFrame], scope: str | None = None
) -> int:
    """Store one crawl as the FIPE Snapshot of `snapshot_date`. Returns rows written.

    `scope` describes a partial crawl (None: the full FIPE table).

    A snapshot that is already complete is never touched again: writing the same date
    twice returns 0, so a retried run is harmless.
    """
    _create_tables(con)
    if _is_complete(con, snapshot_date):
        return 0
    prices = pd.concat(list(frames), ignore_index=True)
    prices["ano_modelo"] = prices["ano_modelo"].astype("Int64")  # survives a CSV round trip
    columns = ["snapshot_date", *COLUMNS]
    con.execute("BEGIN")  # DuckDB autocommits otherwise; SQLite accepts it too
    try:
        # Rows left by an earlier failed attempt at this date are replaced, never added to.
        con.execute(f"DELETE FROM {PRICES_TABLE} WHERE snapshot_date = ?", [snapshot_date])
        con.executemany(
            f"INSERT INTO {PRICES_TABLE} ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            [(snapshot_date, *map(_py, row)) for row in prices[COLUMNS].itertuples(index=False)],
        )
        con.execute(
            f"INSERT INTO {SNAPSHOTS_TABLE} (snapshot_date, scope) VALUES (?, ?)",
            [snapshot_date, scope],
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return len(prices)


def latest_snapshot(con) -> Snapshot | None:
    """The most recent complete FIPE Snapshot, or None if there is none."""
    _create_tables(con)
    row = con.execute(f"SELECT MAX(snapshot_date) FROM {SNAPSHOTS_TABLE}").fetchone()
    if row[0] is None:
        return None
    return read_snapshot(con, str(row[0]))


def read_snapshot(con, snapshot_date: str) -> Snapshot:
    """The FIPE Snapshot stored for `snapshot_date`."""
    cursor = con.execute(
        f"SELECT {', '.join(COLUMNS)} FROM {PRICES_TABLE} WHERE snapshot_date = ?",
        [snapshot_date],
    )
    prices = pd.DataFrame(cursor.fetchall(), columns=COLUMNS)
    (scope,) = con.execute(
        f"SELECT scope FROM {SNAPSHOTS_TABLE} WHERE snapshot_date = ?", [snapshot_date]
    ).fetchall()[0]
    return Snapshot(snapshot_date, prices, scope)


def _create_tables(con) -> None:
    con.execute(
        f"""CREATE TABLE IF NOT EXISTS {PRICES_TABLE} (
            snapshot_date VARCHAR NOT NULL,
            tipo_veiculo VARCHAR NOT NULL,
            codigo_fipe VARCHAR NOT NULL,
            marca VARCHAR,
            modelo VARCHAR,
            ano_modelo INTEGER,
            is_zero_km BOOLEAN NOT NULL,
            combustivel VARCHAR,
            sigla_combustivel VARCHAR,
            mes_referencia VARCHAR,
            valor DOUBLE NOT NULL
        )"""
    )
    con.execute(
        f"CREATE TABLE IF NOT EXISTS {SNAPSHOTS_TABLE} "
        "(snapshot_date VARCHAR PRIMARY KEY, scope VARCHAR)"
    )
    columns = [d[0] for d in con.execute(f"SELECT * FROM {SNAPSHOTS_TABLE} LIMIT 0").description]
    if "scope" not in columns:  # stored before scopes existed: those were full crawls
        con.execute(f"ALTER TABLE {SNAPSHOTS_TABLE} ADD COLUMN scope VARCHAR")


def _is_complete(con, snapshot_date: str) -> bool:
    row = con.execute(
        f"SELECT COUNT(*) FROM {SNAPSHOTS_TABLE} WHERE snapshot_date = ?", [snapshot_date]
    ).fetchone()
    return row[0] > 0


def _py(value):
    """numpy/pandas scalars -> plain Python values the DB driver accepts."""
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value
