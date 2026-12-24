"""What-if scenarios (story 23-27).

A scenario runs the very same dbt cost model on a throwaway copy of the warehouse, with some
assumptions overridden, and reads the answers from the copy's marts. The official
warehouse is only ever read: its metrics never change, and a scenario can't drift from the
official cost model because it is the same code.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fleet_intelligence import tools
from fleet_intelligence.marts import provenance
from fleet_intelligence.warehouse import connect, run_dbt

MILEAGE_NOTE = (
    "A mileage override changes that Vehicle's own costs; its Challenger is still priced at "
    "its Vehicle Class's mileage."
)


def simulate_scenario(
    warehouse_path: str | Path,
    year: int,
    discount_rate: float | None = None,
    fuel_prices: dict[str, float] | None = None,
    km_per_month: dict[str, float] | None = None,
) -> dict:
    """Renewal Candidates for `year` and Economic Life changes under a what-if scenario.
    The answer is labeled as a simulation and lists the overrides it applied."""
    with connect(warehouse_path) as con:
        overrides = _validated_overrides(con, discount_rate, fuel_prices, km_per_month)
        baseline = _economic_lives(con)
        started_from = provenance(con)

    with tempfile.TemporaryDirectory(prefix="fleet-scenario-") as scratch:
        scenario = Path(scratch) / "scenario.duckdb"
        shutil.copyfile(warehouse_path, scenario)
        _apply(scenario, overrides)
        run_dbt(scenario)
        with connect(scenario) as con:
            candidates = tools.list_renewal_candidates(con, year)
            simulated = _economic_lives(con)

    watched = set(overrides.get("km_per_month", {}))
    changes = [
        {
            "plate": plate,
            "baseline": baseline[plate],
            "simulated": simulated[plate],
        }
        for plate in sorted(simulated)
        if plate in baseline
        and (plate in watched or simulated[plate]["years"] != baseline[plate]["years"])
    ]
    answer = {
        "simulation": True,
        "overrides": overrides,
        "year": year,
        # The official Pipeline Run the Scenario started from.
        **started_from,
        "currency": "BRL",
        "renewal_candidates": candidates["candidates"],
        "economic_life_changes": changes,
        "message": "Simulation only: the official metrics are unchanged.",
    }
    if watched:
        answer["note"] = MILEAGE_NOTE
    return answer


def _validated_overrides(con, discount_rate, fuel_prices, km_per_month) -> dict:
    overrides: dict = {}
    if discount_rate is not None:
        if not 0 < discount_rate < 1:
            raise ValueError("The Discount Rate must be between 0 and 1, such as 0.15 for 15%.")
        overrides["discount_rate"] = float(discount_rate)
    if fuel_prices:
        known = {fuel for (fuel,) in con.execute("select fuel from fuel_prices").fetchall()}
        unknown = sorted(set(fuel_prices) - known)
        if unknown:
            raise ValueError(f"No fuel named {', '.join(unknown)}. Known: {', '.join(sorted(known))}.")
        if any(price <= 0 for price in fuel_prices.values()):
            raise ValueError("Fuel prices must be positive.")
        overrides["fuel_prices"] = {fuel: float(price) for fuel, price in fuel_prices.items()}
    if km_per_month:
        normalized = {plate.strip().upper(): km for plate, km in km_per_month.items()}
        known = {
            plate for (plate,) in con.execute("select plate from mart_vehicles").fetchall()
        }
        unknown = sorted(set(normalized) - known)
        if unknown:
            raise ValueError(f"No Vehicle with plate {', '.join(unknown)} in the Fleet.")
        if any(km <= 0 for km in normalized.values()):
            raise ValueError("km_per_month must be positive.")
        overrides["km_per_month"] = {plate: float(km) for plate, km in normalized.items()}
    if not overrides:
        raise ValueError(
            "Give at least one override: discount_rate, fuel_prices or km_per_month."
        )
    return overrides


def _apply(scenario: Path, overrides: dict) -> None:
    import duckdb

    con = duckdb.connect(str(scenario))
    try:
        if "discount_rate" in overrides:
            con.execute("update global_assumptions set discount_rate = ?", [overrides["discount_rate"]])
        for fuel, price in overrides.get("fuel_prices", {}).items():
            con.execute("update fuel_prices set price = ? where fuel = ?", [price, fuel])
        for plate, km in overrides.get("km_per_month", {}).items():
            con.execute("insert into vehicle_overrides values (?, ?)", [plate, km])
    finally:
        con.close()


def _economic_lives(con) -> dict[str, dict]:
    return {
        plate: {"years": int(years), "equivalent_annual_cost": float(eac)}
        for plate, years, eac in con.execute(
            "select plate, economic_life_years, economic_life_equivalent_annual_cost "
            "from mart_vehicles where is_evaluable"
        ).fetchall()
    }
