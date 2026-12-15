"""Command line: crawl FIPE, build the warehouse and serve the agent, without Airflow.

    python -m fleet_intelligence crawl --brands 21 23 59
    python -m fleet_intelligence build
    python -m fleet_intelligence serve
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
from pathlib import Path
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")
DEFAULT_WAREHOUSE = Path(os.environ.get("FLEET_WAREHOUSE_PATH", "data/fleet_intelligence.duckdb"))


def crawl(warehouse: Path, vehicle_types: list[str], brands: list[str] | None, date: str) -> None:
    import duckdb

    from fipe_pipeline.client import FipeClient
    from fipe_pipeline.extract import extract_prices
    from fipe_pipeline.snapshots import write_snapshot

    client = FipeClient()
    frames = []
    for vehicle_type in vehicle_types:
        print(f"Crawling FIPE {vehicle_type} (brands: {brands or 'all'})...")
        frames.append(extract_prices(client, vehicle_type, brand_codes=brands))
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse))
    try:
        rows = write_snapshot(con, date, frames)
    finally:
        con.close()
    print(f"FIPE Snapshot {date}: {rows} prices stored in {warehouse}.")


def build(warehouse: Path, seed: int) -> None:
    from fleet_intelligence.assumptions import Assumptions
    from fleet_intelligence.warehouse import build as build_warehouse

    plates = build_warehouse(warehouse, Assumptions.load(), seed=seed)
    print(f"Warehouse built: {len(plates)} Vehicles, for example {', '.join(plates[:3])}.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="fleet_intelligence")
    parser.add_argument("--warehouse", type=Path, default=DEFAULT_WAREHOUSE)
    commands = parser.add_subparsers(dest="command", required=True)

    crawl_cmd = commands.add_parser("crawl", help="store a FIPE Snapshot")
    crawl_cmd.add_argument("--vehicle-types", nargs="+", default=["carros"])
    crawl_cmd.add_argument("--brands", nargs="+", help="FIPE brand codes; default: all")
    crawl_cmd.add_argument("--date", default=dt.datetime.now(SAO_PAULO).date().isoformat())

    build_cmd = commands.add_parser("build", help="generate the Fleet and run dbt")
    build_cmd.add_argument("--seed", type=int, default=42)

    commands.add_parser("serve", help="run the MCP server over stdio")

    args = parser.parse_args(argv)
    if args.command == "crawl":
        crawl(args.warehouse, args.vehicle_types, args.brands, args.date)
    elif args.command == "build":
        build(args.warehouse, args.seed)
    else:
        os.environ["FLEET_WAREHOUSE_PATH"] = str(args.warehouse)
        from fleet_intelligence.mcp_server import main as serve

        serve()


if __name__ == "__main__":
    main()
