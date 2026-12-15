"""Command line: crawl FIPE, build the warehouse and serve the agent, without Airflow.

    python -m fleet_intelligence crawl --brands carros=21,23 motos=80 caminhoes=109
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


def crawl(
    warehouse: Path, brands: dict[str, list[str] | None], date: str, catalog_models: bool
) -> None:
    """Store one FIPE Snapshot covering every vehicle type in `brands` (None: all brands).

    With `catalog_models`, only models matching the assumptions catalog's keywords for that
    vehicle type are crawled: minutes instead of hours, for a demo.
    """
    import duckdb

    from fipe_pipeline.client import FipeClient
    from fipe_pipeline.extract import extract_prices
    from fipe_pipeline.snapshots import write_snapshot

    keywords: dict[str, list[str]] = {}
    if catalog_models:
        from fleet_intelligence.assumptions import Assumptions

        for c in Assumptions.load().classes.values():
            keywords.setdefault(c.fipe_vehicle_type, []).extend(c.fipe_model_keywords)

    client = FipeClient()
    frames = []
    for vehicle_type, codes in brands.items():
        print(f"Crawling FIPE {vehicle_type} (brands: {codes or 'all'})...")
        frames.append(
            extract_prices(
                client, vehicle_type, brand_codes=codes, model_keywords=keywords.get(vehicle_type)
            )
        )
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


def _parse_brands(items: list[str]) -> dict[str, list[str] | None]:
    """["carros=21,23", "motos"] -> {"carros": ["21", "23"], "motos": None}"""
    brands = {}
    for item in items:
        vehicle_type, _, codes = item.partition("=")
        brands[vehicle_type] = codes.split(",") if codes else None
    return brands


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="fleet_intelligence")
    parser.add_argument("--warehouse", type=Path, default=DEFAULT_WAREHOUSE)
    commands = parser.add_subparsers(dest="command", required=True)

    crawl_cmd = commands.add_parser("crawl", help="store a FIPE Snapshot")
    crawl_cmd.add_argument(
        "--brands",
        nargs="+",
        default=["carros", "motos", "caminhoes"],
        help="TYPE=CODE,CODE (FIPE brand codes) or TYPE alone for every brand of that type",
    )
    crawl_cmd.add_argument(
        "--catalog-models",
        action="store_true",
        help="crawl only models matching the assumptions catalog's keywords",
    )
    crawl_cmd.add_argument("--date", default=dt.datetime.now(SAO_PAULO).date().isoformat())

    build_cmd = commands.add_parser("build", help="generate the Fleet and run dbt")
    build_cmd.add_argument("--seed", type=int, default=42)

    commands.add_parser("serve", help="run the MCP server over stdio")

    args = parser.parse_args(argv)
    if args.command == "crawl":
        crawl(args.warehouse, _parse_brands(args.brands), args.date, args.catalog_models)
    elif args.command == "build":
        build(args.warehouse, args.seed)
    else:
        os.environ["FLEET_WAREHOUSE_PATH"] = str(args.warehouse)
        from fleet_intelligence.mcp_server import main as serve

        serve()


if __name__ == "__main__":
    main()
