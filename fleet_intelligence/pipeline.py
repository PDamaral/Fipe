"""The steps of a Pipeline Run, shared by the Airflow DAG and the local build (#15).

    crawl FIPE (one step per vehicle type) -> store the FIPE Snapshot
    -> load the Fleet and the assumptions -> dbt build (models and data tests)

The DAG runs the extracts in parallel and each step as its own task; `make build` runs the
same functions one after the other.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from fleet_intelligence.assumptions import Assumptions

VEHICLE_TYPES = ("carros", "motos", "caminhoes")


def catalog_keywords(assumptions: Assumptions) -> dict[str, list[str]]:
    """The FIPE model keywords of the catalog's Vehicle Classes, by FIPE vehicle type."""
    keywords: dict[str, list[str]] = {}
    for vehicle_class in assumptions.classes.values():
        keywords.setdefault(vehicle_class.fipe_vehicle_type, []).extend(
            vehicle_class.fipe_model_keywords
        )
    return keywords


def extract_vehicle_type(
    vehicle_type: str,
    brand_codes: list[str] | None = None,
    model_keywords: list[str] | None = None,
    client=None,
) -> pd.DataFrame:
    """Every FIPE Price of one vehicle type (None: every brand, every model)."""
    from fipe_pipeline.client import FipeClient
    from fipe_pipeline.extract import extract_prices

    return extract_prices(
        client or FipeClient(),
        vehicle_type,
        brand_codes=brand_codes,
        model_keywords=model_keywords,
    )


def snapshot_scope(
    brands: dict[str, list[str] | None], catalog_models: bool = False
) -> str | None:
    """What a crawl of `brands` ({vehicle type: brand codes, None for every brand}) covers,
    or None when it is the full FIPE table."""
    parts = []
    for vehicle_type in VEHICLE_TYPES:
        if vehicle_type not in brands:
            parts.append(f"{vehicle_type} not crawled")
        elif brands[vehicle_type]:
            parts.append(f"{vehicle_type} brands {', '.join(brands[vehicle_type])}")
        else:
            parts.append(f"{vehicle_type} every brand")
    full = all(brands.get(t, "missing") is None for t in VEHICLE_TYPES) and not catalog_models
    if full:
        return None
    if catalog_models:
        parts.append("only FIPE Models matching the assumptions catalog's keywords")
    return "Partial FIPE crawl: " + "; ".join(parts)


def store_snapshot(
    warehouse: str | Path, date: str, frames: list[pd.DataFrame], scope: str | None = None
) -> int:
    """Store the extracts as one dated FIPE Snapshot (never overwritten, ADR 0007), with
    the scope of a partial crawl. One writer: DuckDB allows a single writing process at a
    time."""
    import duckdb

    from fipe_pipeline.snapshots import write_snapshot

    warehouse = Path(warehouse)
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse))
    try:
        return write_snapshot(con, date, frames, scope=scope)
    finally:
        con.close()
