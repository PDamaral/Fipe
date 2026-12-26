"""MCP server: exposes the agent tools to any MCP client (ADR 0006).

A thin adapter with no business logic and no LLM of its own. The warehouse path comes
from FLEET_WAREHOUSE_PATH; every tool opens its own read-only connection.
"""

from __future__ import annotations

import functools
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from fleet_intelligence import events, plan, simulation, tools
from fleet_intelligence.warehouse import DEFAULT_WAREHOUSE, connect, connect_for_writing

INSTRUCTIONS = """\
Fleet Intelligence helps a Fleet Manager decide when to renew each Vehicle of a logistics
fleet. Every figure comes from pre-computed, tested metrics: never estimate or recompute a
number yourself, and say so when a question isn't covered by the tools. Amounts are in BRL.
Every answer carries fipe_snapshot_date and pipeline_run: when you give figures, say which
FIPE Snapshot they are based on. When fipe_snapshot_full is false, the snapshot is a partial
crawl: say so, quoting fipe_snapshot_scope, and never present its prices as the whole market.
The only data you can write are Operational Events (maintenance, refuelling, odometer), and
only after showing the preview and getting the Fleet Manager's confirmation.
"""

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Appends only: nothing is ever overwritten or deleted (ADR 0005).
APPEND_ONLY = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)


def _with_chart(answer: dict) -> list:
    """A tool's structured answer as text, and its chart (if any) as an image."""
    chart = answer.pop("chart", None)
    if chart is None:
        return [answer]
    return [answer, Image(data=chart["data"], format="png")]


def _explaining(server: MCPServer):
    """`server.tool`, but a refusal (an unknown plate, a year before the FIPE Snapshot, an
    invalid scenario) reaches the client with its reason. The SDK keeps only a ToolError's
    message; any other exception becomes a bare "Error executing tool", and the agent could
    not tell the Fleet Manager what was wrong."""

    def tool(**options):
        def register(fn):
            @functools.wraps(fn)
            def explained(*args, **kwargs):
                try:
                    return fn(*args, **kwargs)
                except (LookupError, ValueError) as error:
                    raise ToolError(str(error)) from error

            return server.tool(**options)(explained)

        return register

    return tool


def create_server(warehouse_path: str | Path) -> MCPServer:
    server = MCPServer("Fleet Intelligence", instructions=INSTRUCTIONS)
    tool = _explaining(server)

    @tool(annotations=READ_ONLY)
    def explain_vehicle_cost(plate: str) -> dict:
        """Explain why a Vehicle costs what it does, in BRL: its cost of ownership for each
        year of life so far (Depreciation, fuel, Preventive and Corrective Maintenance, tires,
        Fixed Costs, Downtime days and their cost), its Equivalent Annual Cost so far, its
        Economic Life, how each cost compares with its Vehicle Class (1.0 = as expected, 2.0 = twice), its
        mileage (latest odometer and km in the last 12 months), and its Implements with their
        own book value and maintenance (kept apart from the Vehicle's).

        Args:
            plate: the Vehicle's license plate, for example RIO2A24.
        """
        with connect(warehouse_path) as con:
            return tools.explain_vehicle_cost(con, plate)

    @tool(annotations=READ_ONLY)
    def list_renewal_candidates(year: int, vehicle_class: str | None = None) -> dict:
        """List the Renewal Candidates for a year: Vehicles (Defenders) whose cost of keeping
        them one more year exceeds the Equivalent Annual Cost of their Challenger (a 0 km
        Vehicle of the same FIPE Model), biggest savings first, in BRL, with each Defender's
        age and Economic Life. For each Implement on a
        candidate (refrigerated box, tail lift...), says whether to transfer it to the
        Challenger or buy a new one, and what that saves. Vehicles that can't be evaluated are
        listed separately with the reason; never treat them as "keep".

        Args:
            year: the calendar year to plan, after the FIPE Snapshot's year.
            vehicle_class: optional, such as "Heavy Truck" or "Light Utility".
        """
        with connect(warehouse_path) as con:
            return tools.list_renewal_candidates(con, year, vehicle_class)

    @tool(annotations=READ_ONLY)
    def get_renewal_plan(
        first_year: int, last_year: int, capital_cap_per_year: float | None = None
    ) -> list:
        """Plan Renewals year by year and the capital each year takes, in BRL: which Vehicles
        to renew, each one's Challenger price, the Defender's resale value, the decision for
        each Implement and the net capital. Without a cap, every Vehicle is renewed in the
        first year it is a Renewal Candidate. With a capital cap per year: Renewals deferred
        in an earlier year go first (oldest deferral first), then the year's new Renewal
        Candidates, biggest savings first within each; one that doesn't fit what is left of
        the year's capital is deferred again, while smaller ones that fit still go ahead.
        Anything still deferred at the end is listed as not renewed within the horizon.

        Args:
            first_year: first calendar year of the plan, after the FIPE Snapshot's year.
            last_year: last calendar year of the plan (at most 10 years in all).
            capital_cap_per_year: optional, the most capital finance allows per year.
        """
        with connect(warehouse_path) as con:
            return _with_chart(
                plan.get_renewal_plan(con, first_year, last_year, capital_cap_per_year)
            )

    @tool(annotations=READ_ONLY)
    def get_equivalent_annual_cost_curve(plate: str) -> list:
        """The curve behind a Vehicle's Economic Life: its Equivalent Annual Cost (BRL a
        year) for keeping it 1, 2, 3... years, lowest at its Economic Life, with a chart
        marking that point and the Vehicle's age today. Show the chart as it comes.

        Args:
            plate: the Vehicle's license plate.
        """
        with connect(warehouse_path) as con:
            return _with_chart(tools.get_equivalent_annual_cost_curve(con, plate))

    @tool(annotations=READ_ONLY)
    def get_class_cost_breakdown() -> list:
        """What a Vehicle of each Vehicle Class costs per year on average (BRL per
        Vehicle-year), split into Depreciation, fuel, Preventive and Corrective Maintenance,
        tires, Fixed Costs and Downtime Cost, with a chart."""
        with connect(warehouse_path) as con:
            return _with_chart(tools.get_class_cost_breakdown(con))

    @tool(annotations=READ_ONLY)
    def compare_with_peers(plate: str) -> dict:
        """Compare a Vehicle with its peers: the other Vehicles of its Vehicle Class in the
        same year of life (its latest completed one), per cost component, in BRL. A ratio of
        2.0 means it cost twice its peers' average. Use it to tell an unlucky Vehicle from a
        normal one; explain_vehicle_cost compares it with the Class Cost Curve instead.

        Args:
            plate: the Vehicle's license plate.
        """
        with connect(warehouse_path) as con:
            return tools.compare_with_peers(con, plate)

    @tool(annotations=READ_ONLY)
    def simulate_scenario(
        year: int,
        discount_rate: float | None = None,
        fuel_prices: dict[str, float] | None = None,
        km_per_month: dict[str, float] | None = None,
    ) -> dict:
        """What if? Rerun the cost model with some assumptions changed and see the Renewal
        Candidates for a year and which Vehicles' Economic Life moves, in BRL. Runs on a
        throwaway copy (takes several seconds): the official metrics never change. Always
        tell the Fleet Manager the answer is a simulation and which assumptions changed.

        Args:
            year: the calendar year to list Renewal Candidates for.
            discount_rate: optional, such as 0.15 for 15% a year.
            fuel_prices: optional, BRL per liter by fuel, such as {"diesel": 7.80}.
            km_per_month: optional, by plate, such as {"RIO2A24": 2000}.
        """
        return simulation.simulate_scenario(
            warehouse_path, year, discount_rate, fuel_prices, km_per_month
        )

    @tool(annotations=READ_ONLY)
    def get_assumptions(scope: str | None = None) -> dict:
        """The assumptions behind every figure (mileage, consumption, maintenance curves,
        tax and insurance rates, fuel prices, Discount Rate...), each with its value and its
        source: a public reference, or "Illustrative: author's estimate". Use it when the
        Fleet Manager asks where a number comes from; they are starting points to tune.

        Args:
            scope: optional, a Vehicle Class or Implement ("Heavy Truck", "Refrigerated
                Box"), "Fleet" or "Fuel prices".
        """
        with connect(warehouse_path) as con:
            return tools.get_assumptions(con, scope)

    @tool(annotations=APPEND_ONLY)
    def preview_operational_event(event: dict) -> dict:
        """Check an Operational Event the Fleet Manager wants to record, without recording it.
        Returns the normalized event and either a preview_id or the problems to fix. Show the
        preview to the Fleet Manager and record it only once they confirm.

        Args:
            event: one of
              {"type": "maintenance", "plate", "date" (YYYY-MM-DD),
               "kind": "preventive" | "corrective", "cost", "downtime_days", "note"?}
              {"type": "refuelling", "plate", "date", "liters", "cost", "odometer_km", "note"?}
              {"type": "odometer_reading", "plate", "date", "odometer_km", "note"?}
              To fix a mistake, send the corrected event with "corrects_event_id": the id
              of the event it replaces. Events are never edited or deleted.
        """
        with connect_for_writing(warehouse_path) as con:
            return events.preview_operational_event(con, event)

    @tool(annotations=APPEND_ONLY)
    def record_operational_event(preview_id: str) -> dict:
        """Record a previewed Operational Event. Only call this after the Fleet Manager has
        seen the preview and confirmed it. The event is validated again, appended, and
        reaches the metrics after the next pipeline run.

        Args:
            preview_id: the id preview_operational_event returned.
        """
        with connect_for_writing(warehouse_path) as con:
            return events.record_operational_event(con, preview_id)

    @tool(annotations=READ_ONLY)
    def list_operational_events(plate: str) -> dict:
        """Every Operational Event recorded for a Vehicle, oldest first, with those a later
        correction replaced marked as corrected.

        Args:
            plate: the Vehicle's license plate.
        """
        with connect(warehouse_path) as con:
            return events.list_operational_events(con, plate)

    return server


def main(warehouse_path: str | Path = DEFAULT_WAREHOUSE) -> None:
    create_server(warehouse_path).run("stdio")


if __name__ == "__main__":
    main()
