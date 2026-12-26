"""Typed reads of the dbt marts that more than one agent tool needs (ADR 0005)."""

from __future__ import annotations

import functools
from dataclasses import dataclass


@dataclass(frozen=True)
class RenewalCandidate:
    plate: str
    vehicle_class: str
    year_of_life: int
    keep_one_more_year_cost: float
    challenger_fipe_model: str
    challenger_price: float
    challenger_equivalent_annual_cost: float
    challenger_economic_life_years: int
    savings_from_renewing: float
    defender_resale_value: float
    renewal_capital: float
    age: int
    economic_life_years: int
    economic_life_equivalent_annual_cost: float


@dataclass(frozen=True)
class ImplementDecision:
    implement_id: str
    implement: str
    age: int
    decision: str
    transfer_equivalent_annual_cost: float | None
    new_equivalent_annual_cost: float
    savings: float | None
    capital: float


def fipe_snapshot(con) -> tuple[str, int]:
    """Date and year of the FIPE Snapshot the warehouse was built from."""
    (snapshot_date,) = con.execute("select max(fipe_snapshot_date) from mart_vehicles").fetchone()
    return str(snapshot_date), int(str(snapshot_date)[:4])


def require_planning_year(con, year: int) -> str:
    """Renewals are planned only for years after the FIPE Snapshot. Returns its date."""
    snapshot_date, snapshot_year = fipe_snapshot(con)
    if year <= snapshot_year:
        raise ValueError(
            f"Renewals are planned for years after the FIPE Snapshot ({snapshot_date}): "
            f"ask for {snapshot_year + 1} or later."
        )
    return snapshot_date


def vehicle_class_filter(con, vehicle_class: str | None) -> tuple[str, list]:
    """SQL filter on a Vehicle Class given by its name ("Heavy Truck") or key, for queries
    that alias mart_vehicles as v."""
    if vehicle_class is None:
        return "", []
    wanted = vehicle_class.strip().lower()
    known = con.execute(
        "select distinct vehicle_class, vehicle_class_label from mart_vehicles"
    ).fetchall()
    for key, label in known:
        if wanted in (key.lower(), label.lower()):
            return "and v.vehicle_class = ?", [key]
    names = ", ".join(sorted(label for _, label in known))
    raise LookupError(f"No Vehicle Class named {vehicle_class!r} in the Fleet. Known: {names}.")


def renewal_candidates(
    con, year: int, vehicle_class: str | None = None
) -> list[RenewalCandidate]:
    """Defenders whose cost of keeping one more year exceeds their Challenger's Equivalent
    Annual Cost in `year`, biggest savings first."""
    class_filter, params = vehicle_class_filter(con, vehicle_class)
    rows = con.execute(
        f"""
        select v.plate, v.vehicle_class_label, k.year_of_life, k.keep_one_more_year_cost,
               k.challenger_fipe_model, r.challenger_price, k.challenger_equivalent_annual_cost,
               k.challenger_economic_life_years, k.savings_from_renewing,
               r.defender_resale_value, r.capital, v.age, v.economic_life_years,
               v.economic_life_equivalent_annual_cost
        from mart_vehicle_keep_cost as k
        inner join mart_vehicles as v on k.plate = v.plate
        inner join mart_renewal_capital as r
            on k.plate = r.plate and k.calendar_year = r.calendar_year
        where k.calendar_year = ? and k.savings_from_renewing > 0 {class_filter}
        order by k.savings_from_renewing desc, v.plate
        """,
        [year, *params],
    ).fetchall()
    return [
        RenewalCandidate(
            plate=plate,
            vehicle_class=label,
            year_of_life=int(year_of_life),
            keep_one_more_year_cost=float(keep),
            challenger_fipe_model=model,
            challenger_price=float(price),
            challenger_equivalent_annual_cost=float(challenger_eac),
            challenger_economic_life_years=int(challenger_life),
            savings_from_renewing=float(savings),
            defender_resale_value=float(resale),
            renewal_capital=float(capital),
            age=int(age),
            economic_life_years=int(life),
            economic_life_equivalent_annual_cost=float(life_eac),
        )
        for (plate, label, year_of_life, keep, model, price, challenger_eac, challenger_life,
             savings, resale, capital, age, life, life_eac) in rows
    ]


def not_evaluable_vehicles(
    con, year: int, vehicle_class: str | None = None
) -> list[tuple[str, str, str]]:
    """(plate, Vehicle Class, reason) for each Vehicle that can't be evaluated in `year`."""
    class_filter, params = vehicle_class_filter(con, vehicle_class)
    return con.execute(
        f"""
        select v.plate, v.vehicle_class_label,
               coalesce(
                   v.not_evaluable_reason,
                   'FIPE has no price for its FIPE Model at the age it reaches in that year.'
               )
        from mart_vehicles as v
        left join mart_vehicle_keep_cost as k on v.plate = k.plate and k.calendar_year = ?
        where k.plate is null {class_filter}
        order by v.plate
        """,
        [year, *params],
    ).fetchall()


def implement_decisions(con, year: int) -> dict[str, list[ImplementDecision]]:
    """Transfer or buy new, for each Implement of each Defender renewed in `year`, by plate."""
    rows = con.execute(
        """
        select plate, implement_id, implement_label, age, decision,
               transfer_equivalent_annual_cost, new_equivalent_annual_cost, savings, capital
        from mart_implement_renewal
        where calendar_year = ?
        order by plate, implement_id
        """,
        [year],
    ).fetchall()
    decisions: dict[str, list[ImplementDecision]] = {}
    for plate, implement_id, label, age, decision, transfer, new, savings, capital in rows:
        decisions.setdefault(plate, []).append(
            ImplementDecision(
                implement_id=implement_id,
                implement=label,
                age=int(age),
                decision=decision,
                transfer_equivalent_annual_cost=_optional_float(transfer),
                new_equivalent_annual_cost=float(new),
                savings=_optional_float(savings),
                capital=float(capital),
            )
        )
    return decisions


def _optional_float(value) -> float | None:
    return None if value is None else float(value)


def uncapped_renewal_plan(con, last_year: int) -> tuple[dict[int, list[str]], dict[int, float]]:
    """The Renewal Plan without a cap, from the year after the FIPE Snapshot to `last_year`
    (ADR 0009): plates renewed each year, and each year's total Renewal Capital."""
    renewals: dict[int, list[str]] = {}
    for plate, year in con.execute(
        """
        select plate, renewal_year from mart_renewal_plan
        where renewal_year <= ?
        order by renewal_year, savings_from_renewing desc, plate
        """,
        [last_year],
    ).fetchall():
        renewals.setdefault(int(year), []).append(plate)
    totals = {
        int(year): float(total)
        for year, total in con.execute(
            "select plan_year, total_renewal_capital from mart_renewal_plan_by_year "
            "where plan_year <= ?",
            [last_year],
        ).fetchall()
    }
    return renewals, totals


def provenance(con) -> dict:
    """The FIPE Snapshot and the Pipeline Run the warehouse's metrics come from (story 42)."""
    row = con.execute(
        "select run_id, finished_at, fleet, seed, fleet_generated, assumptions_hash, "
        "fipe_snapshot_date, fipe_snapshot_full, fipe_snapshot_scope from mart_pipeline_run"
    ).fetchone()
    if row is None:
        return {
            "fipe_snapshot_date": None,
            "fipe_snapshot_full": None,
            "fipe_snapshot_scope": None,
            "pipeline_run": None,
        }
    (run_id, finished_at, fleet, seed, fleet_generated, assumptions_hash, snapshot_date,
     snapshot_full, snapshot_scope) = row
    return {
        "fipe_snapshot_date": str(snapshot_date),
        "fipe_snapshot_full": bool(snapshot_full),
        "fipe_snapshot_scope": snapshot_scope,
        "pipeline_run": {
            "run_id": run_id,
            "finished_at": finished_at.isoformat(timespec="seconds"),
            "fleet": fleet,
            "seed": None if seed is None else int(seed),
            "fleet_generated": fleet_generated,
            "assumptions_hash": assumptions_hash,
        },
    }


def with_provenance(tool):
    """Every answer of a tool taking `con` first says which FIPE Snapshot and Pipeline Run
    it is based on."""

    @functools.wraps(tool)
    def answer_with_provenance(con, *args, **kwargs):
        return {**tool(con, *args, **kwargs), **provenance(con)}

    return answer_with_provenance
