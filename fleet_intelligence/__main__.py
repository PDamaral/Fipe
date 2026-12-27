"""Command line: crawl FIPE, build the warehouse and serve the agent, without Airflow.

    python -m fleet_intelligence crawl --brands carros=21,23 motos=80 caminhoes=109
    python -m fleet_intelligence build
    python -m fleet_intelligence serve
    python -m fleet_intelligence demo
    python -m fleet_intelligence mcp-config
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from fleet_intelligence.events import SAO_PAULO
from fleet_intelligence.pipeline import VEHICLE_TYPES
from fleet_intelligence.warehouse import DEFAULT_WAREHOUSE


def crawl(
    warehouse: Path, brands: dict[str, list[str] | None], date: str, catalog_models: bool
) -> None:
    """Store one FIPE Snapshot covering every vehicle type in `brands` (None: all brands).

    With `catalog_models`, only models matching the assumptions catalog's keywords for that
    vehicle type are crawled: minutes instead of hours, for a demo.
    """
    from fleet_intelligence.assumptions import Assumptions
    from fleet_intelligence.pipeline import (
        catalog_keywords,
        extract_vehicle_type,
        snapshot_scope,
        store_snapshot,
    )

    keywords = catalog_keywords(Assumptions.load()) if catalog_models else {}
    frames = []
    for vehicle_type, codes in brands.items():
        print(f"Crawling FIPE {vehicle_type} (brands: {codes or 'all'})...")
        frames.append(extract_vehicle_type(vehicle_type, codes, keywords.get(vehicle_type)))
    scope = snapshot_scope(brands, catalog_models)
    rows = store_snapshot(warehouse, date, frames, scope)
    print(f"FIPE Snapshot {date}: {rows} prices stored in {warehouse} ({scope or 'full table'}).")


def build(warehouse: Path, seed: int) -> None:
    from fleet_intelligence.assumptions import Assumptions
    from fleet_intelligence.warehouse import load_inputs, run_transform

    run = load_inputs(warehouse, Assumptions.load(), seed=seed)
    print("Fleet generated." if run.fleet_generated else "Same seed and catalog: Fleet kept.")
    run_transform(warehouse, run.run_id)
    plates = run.plates
    print(f"Warehouse built: {len(plates)} Vehicles, for example {', '.join(plates[:3])}.")


def mcp_config(warehouse: Path) -> dict:
    """The MCP client configuration for this checkout, ready to paste: this Python, this
    repo, this warehouse."""
    repo = Path(__file__).resolve().parent.parent
    return {
        "mcpServers": {
            "fleet-intelligence": {
                "command": sys.executable,
                "args": [
                    "-m", "fleet_intelligence", "--warehouse", str(warehouse.resolve()), "serve"
                ],
                "cwd": str(repo),
            }
        }
    }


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
        default=list(VEHICLE_TYPES),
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
    demo_cmd = commands.add_parser(
        "demo", help="replay a scripted Fleet Manager conversation against the real tools"
    )
    demo_cmd.add_argument("--pace", type=float, default=0.0, help="seconds between steps")
    demo_cmd.add_argument("--charts", type=Path, default=Path("demo_output"))
    commands.add_parser("mcp-config", help="print the MCP client configuration to paste")

    args = parser.parse_args(argv)
    if args.command == "crawl":
        crawl(args.warehouse, _parse_brands(args.brands), args.date, args.catalog_models)
    elif args.command == "build":
        build(args.warehouse, args.seed)
    elif args.command == "demo":
        from fleet_intelligence.demo import main as demo

        demo(charts=args.charts, pace=args.pace)
    elif args.command == "mcp-config":
        print(json.dumps(mcp_config(args.warehouse), indent=2))
    else:
        from fleet_intelligence.mcp_server import main as serve

        serve(args.warehouse)


if __name__ == "__main__":
    main()
