"""Agent tools: typed reads of the dbt marts. They never compute official metrics (ADR 0005)."""

from __future__ import annotations

COST_COMPONENTS = (
    "depreciation",
    "fuel",
    "preventive_maintenance",
    "corrective_maintenance",
    "tires",
    "fixed_costs",
    "downtime_cost",
)


def explain_vehicle_cost(con, plate: str) -> dict:
    """A Vehicle's cost of ownership year by year, its Equivalent Annual Cost so far, its
    Economic Life and how its costs compare with its Vehicle Class."""
    vehicle = con.execute(
        """
        select plate, vehicle_class_label, codigo_fipe, marca, modelo, ano_modelo,
               combustivel, age, fipe_snapshot_date, economic_life_years,
               economic_life_equivalent_annual_cost, fuel_factor, preventive_factor,
               corrective_factor, tires_factor, downtime_factor, not_evaluable_reason
        from mart_vehicles
        where plate = ?
        """,
        [plate],
    ).fetchone()
    if vehicle is None:
        raise LookupError(f"No Vehicle with plate {plate} in the Fleet.")
    (
        plate, label, codigo_fipe, marca, modelo, ano_modelo, combustivel, age, snapshot,
        life_years, life_eac, fuel_f, preventive_f, corrective_f, tires_f, downtime_f,
        not_evaluable_reason,
    ) = vehicle
    if not_evaluable_reason is not None:
        return {
            "plate": plate,
            "vehicle_class": label,
            "fipe_model": {"codigo_fipe": codigo_fipe, "model_year": int(ano_modelo)},
            "fipe_snapshot_date": str(snapshot),
            "evaluable": False,
            "reason": not_evaluable_reason,
        }

    yearly = con.execute(
        f"""
        select year_of_life, {", ".join(COST_COMPONENTS)}, total_cost
        from mart_vehicle_yearly_cost
        where plate = ? and not is_projected
        order by year_of_life
        """,
        [plate],
    ).fetchall()
    eac = con.execute(
        """
        select equivalent_annual_cost
        from mart_vehicle_equivalent_annual_cost
        where plate = ? and years_kept = ?
        """,
        [plate, age],
    ).fetchone()

    implements = con.execute(
        """
        select implement_id, implement_label, age, book_value, maintenance_this_year
        from mart_implements
        where plate = ?
        order by implement_id
        """,
        [plate],
    ).fetchall()

    return {
        "plate": plate,
        "vehicle_class": label,
        "fipe_model": {
            "codigo_fipe": codigo_fipe,
            "brand": marca,
            "model": modelo,
            "model_year": int(ano_modelo),
            "fuel": combustivel,
        },
        "age": int(age),
        "fipe_snapshot_date": str(snapshot),
        "evaluable": True,
        "currency": "BRL",
        "yearly_costs": [
            {
                "year_of_life": int(row[0]),
                **{name: float(value) for name, value in zip(COST_COMPONENTS, row[1:-1])},
                "total": float(row[-1]),
            }
            for row in yearly
        ],
        "equivalent_annual_cost": float(eac[0]) if eac else None,
        "economic_life": {
            "years": int(life_years),
            "equivalent_annual_cost": float(life_eac),
        },
        "implements": [
            {
                "implement_id": implement_id,
                "implement": implement_label,
                "age": int(implement_age),
                "book_value": float(book_value),
                "maintenance_this_year": float(maintenance),
            }
            for implement_id, implement_label, implement_age, book_value, maintenance in implements
        ],
        "cost_vs_class": {
            "fuel": float(fuel_f),
            "preventive_maintenance": float(preventive_f),
            "corrective_maintenance": float(corrective_f),
            "tires": float(tires_f),
            "downtime": float(downtime_f),
        },
    }


def list_renewal_candidates(con, year: int, vehicle_class: str | None = None) -> dict:
    """The Defenders worth renewing in `year`: those whose cost of keeping them one more year
    exceeds their Challenger's Equivalent Annual Cost, the biggest savings first. Vehicles
    that can't be evaluated for that year are listed separately, with the reason."""
    snapshot_date, snapshot_year = _snapshot(con)
    if year <= snapshot_year:
        raise ValueError(
            f"Renewals are planned for years after the FIPE Snapshot ({snapshot_date}): "
            f"ask for {snapshot_year + 1} or later."
        )
    class_filter, params = _class_filter(con, vehicle_class)

    rows = con.execute(
        f"""
        select v.plate, v.vehicle_class_label, k.year_of_life, k.keep_one_more_year_cost,
               k.challenger_fipe_model, k.challenger_equivalent_annual_cost,
               k.challenger_economic_life_years, k.savings_from_renewing
        from mart_vehicle_keep_cost as k
        inner join mart_vehicles as v on k.plate = v.plate
        where k.calendar_year = ? and k.savings_from_renewing > 0 {class_filter}
        order by k.savings_from_renewing desc, v.plate
        """,
        [year, *params],
    ).fetchall()
    implements = _implement_decisions(con, year)
    not_evaluable = con.execute(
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

    return {
        "year": year,
        "fipe_snapshot_date": snapshot_date,
        "currency": "BRL",
        "candidates": [
            {
                "plate": plate,
                "vehicle_class": label,
                "year_of_life": int(year_of_life),
                "keep_one_more_year_cost": float(keep),
                "challenger": {
                    "fipe_model": challenger_model,
                    "equivalent_annual_cost": float(challenger_eac),
                    "economic_life_years": int(challenger_life),
                },
                "savings_from_renewing": float(savings),
                "implements": implements.get(plate, []),
            }
            for (plate, label, year_of_life, keep, challenger_model, challenger_eac,
                 challenger_life, savings) in rows
        ],
        "not_evaluable": [
            {"plate": plate, "vehicle_class": label, "reason": reason}
            for plate, label, reason in not_evaluable
        ],
    }


def _implement_decisions(con, year: int) -> dict[str, list[dict]]:
    rows = con.execute(
        """
        select plate, implement_id, implement_label, age, decision,
               transfer_equivalent_annual_cost, new_equivalent_annual_cost, savings
        from mart_implement_renewal
        where calendar_year = ?
        order by plate, implement_id
        """,
        [year],
    ).fetchall()
    decisions: dict[str, list[dict]] = {}
    for plate, implement_id, label, age, decision, transfer, new, savings in rows:
        decisions.setdefault(plate, []).append(
            {
                "implement_id": implement_id,
                "implement": label,
                "age": int(age),
                "decision": decision,
                "transfer_equivalent_annual_cost": _money(transfer),
                "new_equivalent_annual_cost": float(new),
                "savings": _money(savings),
                **(
                    {}
                    if transfer is not None
                    else {"note": "No useful life left: it can't be transferred."}
                ),
            }
        )
    return decisions


def _money(value) -> float | None:
    return None if value is None else float(value)


def _snapshot(con) -> tuple[str, int]:
    (snapshot_date,) = con.execute("select max(fipe_snapshot_date) from mart_vehicles").fetchone()
    return str(snapshot_date), int(str(snapshot_date)[:4])


def _class_filter(con, vehicle_class: str | None) -> tuple[str, list]:
    """SQL filter on a Vehicle Class given by its name ("Heavy Truck") or key."""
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


MAX_PLAN_YEARS = 10


def get_renewal_plan(
    con, first_year: int, last_year: int, capital_cap_per_year: float | None = None
) -> dict:
    """Which Vehicles to renew in each year from `first_year` to `last_year`, and the capital
    each year takes. Each year, that year's Renewal Candidates not renewed earlier are taken
    biggest savings first; with a cap, one that doesn't fit what is left of the year's
    capital is deferred and re-evaluated the next year."""
    snapshot_date, snapshot_year = _snapshot(con)
    if first_year <= snapshot_year:
        raise ValueError(
            f"Renewals are planned for years after the FIPE Snapshot ({snapshot_date}): "
            f"start at {snapshot_year + 1} or later."
        )
    if not first_year <= last_year < first_year + MAX_PLAN_YEARS:
        raise ValueError(f"Plan between 1 and {MAX_PLAN_YEARS} years, first year to last.")

    if capital_cap_per_year is not None and capital_cap_per_year <= 0:
        raise ValueError("The capital cap per year must be positive.")

    renewed: set[str] = set()
    years = []
    deferred: list[dict] = []
    for year in range(first_year, last_year + 1):
        left = capital_cap_per_year
        renewals, deferred = [], []
        for candidate in _plan_candidates(con, year):
            if candidate["plate"] in renewed:
                continue
            if left is not None and candidate["capital"] > left:
                deferred.append(
                    {
                        "plate": candidate["plate"],
                        "vehicle_class": candidate["vehicle_class"],
                        "savings_from_renewing": candidate["savings_from_renewing"],
                        "capital": candidate["capital"],
                    }
                )
                continue
            renewals.append(candidate)
            renewed.add(candidate["plate"])
            if left is not None:
                left -= candidate["capital"]
        years.append(
            {
                "year": year,
                "renewals": renewals,
                "total_capital": round(sum(r["capital"] for r in renewals), 2),
                "deferred": deferred,
            }
        )
    return {
        "first_year": first_year,
        "last_year": last_year,
        "capital_cap_per_year": capital_cap_per_year,
        "fipe_snapshot_date": snapshot_date,
        "currency": "BRL",
        "years": years,
        # Still deferred in the last year: renewing them needs more capital or more time.
        "not_renewed_within_horizon": deferred,
    }


def _plan_candidates(con, year: int) -> list[dict]:
    rows = con.execute(
        """
        select v.plate, v.vehicle_class_label, k.savings_from_renewing,
               k.challenger_fipe_model, r.challenger_price, r.defender_resale_value, r.capital
        from mart_vehicle_keep_cost as k
        inner join mart_vehicles as v on k.plate = v.plate
        inner join mart_renewal_capital as r
            on k.plate = r.plate and k.calendar_year = r.calendar_year
        where k.calendar_year = ? and k.savings_from_renewing > 0
        order by k.savings_from_renewing desc, v.plate
        """,
        [year],
    ).fetchall()
    implements = con.execute(
        """
        select plate, implement_id, implement_label, decision, capital
        from mart_implement_renewal
        where calendar_year = ?
        order by plate, implement_id
        """,
        [year],
    ).fetchall()
    by_plate: dict[str, list[dict]] = {}
    for plate, implement_id, label, decision, capital in implements:
        by_plate.setdefault(plate, []).append(
            {
                "implement_id": implement_id,
                "implement": label,
                "decision": decision,
                "capital": float(capital),
            }
        )
    return [
        {
            "plate": plate,
            "vehicle_class": label,
            "savings_from_renewing": float(savings),
            "challenger": {"fipe_model": model, "price": float(price)},
            "defender_resale_value": float(resale),
            "implements": by_plate.get(plate, []),
            "capital": float(capital),
        }
        for plate, label, savings, model, price, resale, capital in rows
    ]
