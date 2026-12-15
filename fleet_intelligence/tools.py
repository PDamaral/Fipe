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
               corrective_factor, tires_factor, downtime_factor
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
    ) = vehicle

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
        "cost_vs_class": {
            "fuel": float(fuel_f),
            "preventive_maintenance": float(preventive_f),
            "corrective_maintenance": float(corrective_f),
            "tires": float(tires_f),
            "downtime": float(downtime_f),
        },
    }
