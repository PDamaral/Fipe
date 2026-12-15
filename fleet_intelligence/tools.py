"""Agent tools: typed reads of the dbt marts. They never compute official metrics (ADR 0005)."""

from __future__ import annotations


def explain_vehicle_cost(con, plate: str) -> dict:
    """A Vehicle's cost of ownership year by year and its Equivalent Annual Cost so far."""
    vehicle = con.execute(
        """
        select plate, vehicle_class_label, codigo_fipe, marca, modelo, ano_modelo,
               combustivel, age, fipe_snapshot_date
        from mart_vehicles
        where plate = ?
        """,
        [plate],
    ).fetchone()
    if vehicle is None:
        raise LookupError(f"No Vehicle with plate {plate} in the Fleet.")
    (plate, label, codigo_fipe, marca, modelo, ano_modelo, combustivel, age, snapshot) = vehicle

    yearly = con.execute(
        """
        select year_of_life, depreciation, fixed_costs, total_cost
        from mart_vehicle_yearly_cost
        where plate = ?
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
                "year_of_life": int(year),
                "depreciation": float(depreciation),
                "fixed_costs": float(fixed),
                "total": float(total),
            }
            for year, depreciation, fixed, total in yearly
        ],
        "equivalent_annual_cost": float(eac[0]) if eac else None,
    }
