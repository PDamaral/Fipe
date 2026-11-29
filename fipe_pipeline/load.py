"""Load a FIPE extract into a SQL table, replacing the same reference month."""

from __future__ import annotations

import pandas as pd

TABLE = "tabela_fipe"


def load_prices(df: pd.DataFrame, con, table: str = TABLE) -> int:
    """Idempotent load: rows for the same vehicle type and reference month are replaced.

    `con` is a SQLAlchemy engine/connection or a sqlite3 connection.
    Returns the number of rows written.
    """
    if df.empty:
        return 0

    vehicle_type = df["tipo_veiculo"].iloc[0]
    months = df["mes_referencia"].unique().tolist()

    if _table_exists(con, table):
        placeholders = ", ".join(["?"] * len(months)) if _is_sqlite(con) else None
        if placeholders is not None:
            con.execute(
                f"DELETE FROM {table} WHERE tipo_veiculo = ? AND mes_referencia IN ({placeholders})",
                [vehicle_type, *months],
            )
        else:
            from sqlalchemy import bindparam, text

            stmt = text(
                f"DELETE FROM {table} WHERE tipo_veiculo = :tipo AND mes_referencia IN :meses"
            ).bindparams(bindparam("meses", expanding=True))
            with con.begin() as conn:
                conn.execute(stmt, {"tipo": vehicle_type, "meses": months})

    df.to_sql(table, con, if_exists="append", index=False, chunksize=1000)
    return len(df)


def _is_sqlite(con) -> bool:
    return con.__class__.__module__.startswith("sqlite3")


def _table_exists(con, table: str) -> bool:
    if _is_sqlite(con):
        row = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return row is not None
    from sqlalchemy import inspect

    return inspect(con).has_table(table)
