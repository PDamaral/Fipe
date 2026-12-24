"""Agent tools: typed reads of the dbt marts. They never compute official metrics (ADR 0005)."""

from __future__ import annotations

from fleet_intelligence import charts, marts
from fleet_intelligence.marts import with_provenance

COST_COMPONENTS = (
    "depreciation",
    "fuel",
    "preventive_maintenance",
    "corrective_maintenance",
    "tires",
    "fixed_costs",
    "downtime_cost",
)


@with_provenance
def explain_vehicle_cost(con, plate: str) -> dict:
    """A Vehicle's cost of ownership year by year, its Equivalent Annual Cost so far, its
    Economic Life and how its costs compare with its Vehicle Class."""
    plate = plate.strip().upper()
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
        select year_of_life, {", ".join(COST_COMPONENTS)}, downtime_days, total_cost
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

    mileage = con.execute(
        "select odometer_km, read_on, km_last_12_months from mart_vehicle_mileage "
        "where plate = ?",
        [plate],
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
                **{name: float(value) for name, value in zip(COST_COMPONENTS, row[1:-2])},
                "downtime_days": float(row[-2]),
                "total": float(row[-1]),
            }
            for row in yearly
        ],
        "equivalent_annual_cost": float(eac[0]) if eac else None,
        "economic_life": {
            "years": int(life_years),
            "equivalent_annual_cost": float(life_eac),
        },
        "mileage": _mileage(mileage),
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


@with_provenance
def list_renewal_candidates(con, year: int, vehicle_class: str | None = None) -> dict:
    """The Defenders worth renewing in `year`: those whose cost of keeping them one more year
    exceeds their Challenger's Equivalent Annual Cost, the biggest savings first. Vehicles
    that can't be evaluated for that year are listed separately, with the reason."""
    snapshot_date = marts.require_planning_year(con, year)
    implements = marts.implement_decisions(con, year)
    return {
        "year": year,
        "fipe_snapshot_date": snapshot_date,
        "currency": "BRL",
        "candidates": [
            {
                "plate": c.plate,
                "vehicle_class": c.vehicle_class,
                "age": c.age,
                "economic_life": {
                    "years": c.economic_life_years,
                    "equivalent_annual_cost": c.economic_life_equivalent_annual_cost,
                },
                "year_of_life": c.year_of_life,
                "keep_one_more_year_cost": c.keep_one_more_year_cost,
                "challenger": {
                    "fipe_model": c.challenger_fipe_model,
                    "equivalent_annual_cost": c.challenger_equivalent_annual_cost,
                    "economic_life_years": c.challenger_economic_life_years,
                },
                "savings_from_renewing": c.savings_from_renewing,
                "implements": [
                    _implement_decision(i) for i in implements.get(c.plate, [])
                ],
            }
            for c in marts.renewal_candidates(con, year, vehicle_class)
        ],
        "not_evaluable": [
            {"plate": plate, "vehicle_class": label, "reason": reason}
            for plate, label, reason in marts.not_evaluable_vehicles(con, year, vehicle_class)
        ],
    }


def _mileage(row) -> dict | None:
    if row is None:
        return None
    odometer_km, read_on, km_last_12_months = row
    return {
        "odometer_km": None if odometer_km is None else float(odometer_km),
        "read_on": None if read_on is None else str(read_on),
        "km_last_12_months": None if km_last_12_months is None else float(km_last_12_months),
    }


def _implement_decision(decision: marts.ImplementDecision) -> dict:
    answer = {
        "implement_id": decision.implement_id,
        "implement": decision.implement,
        "age": decision.age,
        "decision": decision.decision,
        "transfer_equivalent_annual_cost": decision.transfer_equivalent_annual_cost,
        "new_equivalent_annual_cost": decision.new_equivalent_annual_cost,
        "savings": decision.savings,
    }
    if decision.transfer_equivalent_annual_cost is None:
        answer["note"] = "No useful life left: it can't be transferred."
    return answer


BENCHMARK_COMPONENTS = (
    "depreciation",
    "fuel",
    "preventive_maintenance",
    "corrective_maintenance",
    "tires",
    "fixed_costs",
    "downtime_cost",
)


@with_provenance
def compare_with_peers(con, plate: str) -> dict:
    """A Vehicle's latest completed year of life against its Peer Benchmark: the other
    Vehicles of its Vehicle Class in that same year of life, per cost component."""
    plate = plate.strip().upper()
    vehicle = con.execute(
        "select vehicle_class_label, fipe_snapshot_date, not_evaluable_reason "
        "from mart_vehicles where plate = ?",
        [plate],
    ).fetchone()
    if vehicle is None:
        raise LookupError(f"No Vehicle with plate {plate} in the Fleet.")
    label, snapshot, not_evaluable_reason = vehicle
    base = {
        "plate": plate,
        "vehicle_class": label,
        "fipe_snapshot_date": str(snapshot),
        "currency": "BRL",
    }
    if not_evaluable_reason is not None:
        return {**base, "evaluable": False, "reason": not_evaluable_reason}

    columns = [*BENCHMARK_COMPONENTS, "total_cost"]
    selected = ", ".join(
        f"{c}, {c}_peer_average, {c}_ratio" for c in columns
    )
    row = con.execute(
        f"select year_of_life, peers, {selected} from mart_vehicle_peer_benchmark "
        "where plate = ?",
        [plate],
    ).fetchone()
    if row is None:
        return {
            **base,
            "peers": 0,
            "components": None,
            "total": None,
            "note": "It hasn't completed a year of life yet: nothing to compare.",
        }
    year_of_life, peers, *values = row
    figures = {
        column: {
            "vehicle": float(values[3 * n]),
            "peer_average": None if values[3 * n + 1] is None else float(values[3 * n + 1]),
            "ratio": None if values[3 * n + 2] is None else float(values[3 * n + 2]),
        }
        for n, column in enumerate(columns)
    }
    answer = {**base, "year_of_life": int(year_of_life), "peers": int(peers)}
    if peers == 0:
        return {
            **answer,
            "components": None,
            "total": None,
            "note": f"There is no other {label} in its year of life {year_of_life}: "
            "no peers to compare with. Its cost against the Class Cost Curve is in "
            "explain_vehicle_cost.",
        }
    total = figures.pop("total_cost")
    return {**answer, "components": figures, "total": total}


COMPONENT_LABELS = {
    "depreciation": "Depreciation",
    "fuel": "Fuel",
    "preventive_maintenance": "Preventive Maintenance",
    "corrective_maintenance": "Corrective Maintenance",
    "tires": "Tires",
    "fixed_costs": "Fixed Costs",
    "downtime_cost": "Downtime Cost",
}


@with_provenance
def get_equivalent_annual_cost_curve(con, plate: str) -> dict:
    """A Vehicle's Equivalent Annual Cost for keeping it 1, 2, ... years, its Economic Life
    (the lowest point) and a chart of the curve."""
    plate = plate.strip().upper()
    vehicle = con.execute(
        "select vehicle_class_label, age, fipe_snapshot_date, economic_life_years, "
        "economic_life_equivalent_annual_cost, not_evaluable_reason "
        "from mart_vehicles where plate = ?",
        [plate],
    ).fetchone()
    if vehicle is None:
        raise LookupError(f"No Vehicle with plate {plate} in the Fleet.")
    label, age, snapshot, life, lowest, not_evaluable_reason = vehicle
    if not_evaluable_reason is not None:
        return {"plate": plate, "vehicle_class": label, "fipe_snapshot_date": str(snapshot),
                "evaluable": False, "reason": not_evaluable_reason}
    curve = [
        (int(years), float(eac))
        for years, eac in con.execute(
            "select years_kept, equivalent_annual_cost from mart_vehicle_equivalent_annual_cost "
            "where plate = ? order by years_kept",
            [plate],
        ).fetchall()
    ]
    return {
        "plate": plate,
        "vehicle_class": label,
        "age": int(age),
        "fipe_snapshot_date": str(snapshot),
        "currency": "BRL",
        "curve": [{"years_kept": n, "equivalent_annual_cost": eac} for n, eac in curve],
        "economic_life": {"years": int(life), "equivalent_annual_cost": float(lowest)},
        "chart": charts.equivalent_annual_cost_curve(
            plate, label, curve, int(life), float(lowest), int(age)
        ),
    }


@with_provenance
def get_class_cost_breakdown(con) -> dict:
    """What a Vehicle of each Vehicle Class costs per year on average, by cost component,
    with a chart."""
    snapshot_date, _ = marts.fipe_snapshot(con)
    rows = con.execute(
        f"select vehicle_class_label, vehicle_years, {', '.join(COMPONENT_LABELS)} "
        "from mart_class_cost_breakdown order by vehicle_class_label"
    ).fetchall()
    classes = [
        {
            "vehicle_class": label,
            "vehicle_years": int(vehicle_years),
            "components": {
                name: float(value) for name, value in zip(COMPONENT_LABELS, values, strict=True)
            },
        }
        for label, vehicle_years, *values in rows
    ]
    for entry in classes:
        entry["total"] = round(sum(entry["components"].values()), 2)
    return {
        "fipe_snapshot_date": snapshot_date,
        "currency": "BRL",
        "per": "Vehicle-year",
        "classes": classes,
        "chart": charts.class_cost_breakdown(
            [(c["vehicle_class"], c["components"]) for c in classes], COMPONENT_LABELS
        ),
    }


TUNING_NOTE = (
    "Every assumption is a starting point, not a measurement of a real fleet: tune it to "
    "the business (routes, contracts, maintenance policy, region)."
)


@with_provenance
def get_assumptions(con, scope: str | None = None) -> dict:
    """The assumptions behind the metrics, each with its value and source. `scope` narrows
    them to a Vehicle Class or Implement ("Heavy Truck", "Refrigerated Box"), "Fleet" or
    "Fuel prices"."""
    rows = con.execute(
        "select scope, name, value, source from mart_assumptions order by entry"
    ).fetchall()
    scopes = sorted({row[0] for row in rows})
    if scope is not None:
        wanted = scope.strip().lower()
        rows = [row for row in rows if row[0].lower() == wanted]
        if not rows:
            raise LookupError(f"No assumptions for {scope!r}. Known: {', '.join(scopes)}.")
    return {
        "note": TUNING_NOTE,
        "assumptions": [
            {"scope": s, "name": name, "value": value, "source": source}
            for s, name, value, source in rows
        ],
    }
