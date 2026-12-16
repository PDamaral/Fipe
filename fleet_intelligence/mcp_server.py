"""MCP server: exposes the agent tools to any MCP client (ADR 0006).

A thin adapter with no business logic and no LLM of its own. The warehouse path comes
from FLEET_WAREHOUSE_PATH; every tool opens its own read-only connection.
"""

from __future__ import annotations

import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from fleet_intelligence import tools
from fleet_intelligence.warehouse import connect

INSTRUCTIONS = """\
Fleet Intelligence helps a Fleet Manager decide when to renew each Vehicle of a logistics
fleet. Every figure comes from pre-computed, tested metrics: never estimate or recompute a
number yourself, and say so when a question isn't covered by the tools. Amounts are in BRL.
"""

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


def create_server(warehouse_path: str | Path) -> MCPServer:
    server = MCPServer("Fleet Intelligence", instructions=INSTRUCTIONS)

    @server.tool(annotations=READ_ONLY)
    def explain_vehicle_cost(plate: str) -> dict:
        """Explain why a Vehicle costs what it does, in BRL: its cost of ownership for each
        year of life so far (Depreciation, fuel, Preventive and Corrective Maintenance, tires,
        Fixed Costs, Downtime Cost), its Equivalent Annual Cost so far, its Economic Life, how
        each cost compares with its Vehicle Class (1.0 = as expected, 2.0 = twice), and its
        Implements with their own book value and maintenance (kept apart from the Vehicle's).

        Args:
            plate: the Vehicle's license plate, for example RIO2A24.
        """
        with connect(warehouse_path) as con:
            return tools.explain_vehicle_cost(con, plate.strip().upper())

    @server.tool(annotations=READ_ONLY)
    def list_renewal_candidates(year: int, vehicle_class: str | None = None) -> dict:
        """List the Renewal Candidates for a year: Vehicles (Defenders) whose cost of keeping
        them one more year exceeds the Equivalent Annual Cost of a new Vehicle of the same
        FIPE Model (their Challenger), biggest savings first, in BRL. For each Implement on a
        candidate (refrigerated box, tail lift...), says whether to transfer it to the new
        Vehicle or buy a new one, and what that saves. Vehicles that can't be evaluated are
        listed separately with the reason; never treat them as "keep".

        Args:
            year: the calendar year to plan, after the FIPE Snapshot's year.
            vehicle_class: optional, such as "Heavy Truck" or "Light Utility".
        """
        with connect(warehouse_path) as con:
            return tools.list_renewal_candidates(con, year, vehicle_class)

    @server.tool(annotations=READ_ONLY)
    def get_renewal_plan(
        first_year: int, last_year: int, capital_cap_per_year: float | None = None
    ) -> dict:
        """Plan Renewals year by year and the capital each year takes, in BRL: which Vehicles
        to renew, each one's Challenger price, the Defender's resale value, the decision for
        each Implement and the net capital. With a capital cap per year, Renewal Candidates
        are taken biggest savings first; those that don't fit are deferred to the next year,
        and any still deferred at the end are listed as not renewed within the horizon.

        Args:
            first_year: first calendar year of the plan, after the FIPE Snapshot's year.
            last_year: last calendar year of the plan (at most 10 years in all).
            capital_cap_per_year: optional, the most capital finance allows per year.
        """
        with connect(warehouse_path) as con:
            return tools.get_renewal_plan(con, first_year, last_year, capital_cap_per_year)

    return server


def main() -> None:
    path = os.environ.get("FLEET_WAREHOUSE_PATH", "data/fleet_intelligence.duckdb")
    create_server(Path(path)).run("stdio")


if __name__ == "__main__":
    main()
