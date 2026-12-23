"""Seam 1: what-if scenarios run the same cost model on a copy of the warehouse; the
official metrics never change."""

import pytest

from fleet_intelligence.simulation import simulate_scenario
from fleet_intelligence.tools import explain_vehicle_cost, list_renewal_candidates
from fleet_intelligence.warehouse import connect
from tests.test_tools import renewal_warehouse  # noqa: F401  (module-scoped fixture)

pytest.importorskip("duckdb")
pytest.importorskip("dbt")


def plates_and_savings(candidates):
    return [(c["plate"], round(c["savings_from_renewing"], 2)) for c in candidates]


def test_a_higher_discount_rate_moves_the_challenger_and_the_savings(renewal_warehouse):  # noqa: F811
    # Worked by hand at 15%: the Challenger's lowest EAC rises to 43,483.71 (still at 6
    # years); keeping D through 2027 costs 70,970.80 (saves 27,487.09 by renewing) and B
    # 45,873.00 (saves 2,389.29). A and C stay cheaper to keep.
    answer = simulate_scenario(renewal_warehouse, 2027, discount_rate=0.15)

    assert answer["simulation"] is True
    assert answer["overrides"] == {"discount_rate": 0.15}
    assert plates_and_savings(answer["renewal_candidates"]) == [
        ("OLD3C18", 27_487.09),
        ("LEM0N25", 2_389.29),
    ]
    worst = answer["renewal_candidates"][0]
    assert worst["challenger"]["equivalent_annual_cost"] == 43_483.71
    assert worst["keep_one_more_year_cost"] == 70_970.80


def test_a_dearer_fuel_raises_every_vehicles_costs(renewal_warehouse):  # noqa: F811
    # Gasoline at 8.00 instead of 6.00: Challenger 42,050.17; D saves 30,118.82, B 2,718.83.
    # A Vehicle's fuel Cost Factor compares liters, so its history doesn't cancel the price.
    answer = simulate_scenario(renewal_warehouse, 2027, fuel_prices={"gasoline": 8.00})

    assert answer["overrides"] == {"fuel_prices": {"gasoline": 8.00}}
    assert plates_and_savings(answer["renewal_candidates"]) == [
        ("OLD3C18", 30_118.82),
        ("LEM0N25", 2_718.83),
    ]


def test_running_a_vehicle_harder_brings_its_economic_life_forward(renewal_warehouse):  # noqa: F811
    # A at 2,000 km a month (twice its class): fuel, maintenance and tires double. Its
    # Economic Life falls from 6 to 4 years (EAC 52,377.40) and keeping it through 2027 costs
    # 50,199.60, so it becomes a Renewal Candidate (saves 10,833.65). Its Challenger is
    # still priced at the class's mileage, and the answer says so.
    answer = simulate_scenario(renewal_warehouse, 2027, km_per_month={"rio2a24": 2_000})

    assert answer["overrides"] == {"km_per_month": {"RIO2A24": 2_000.0}}
    (change,) = answer["economic_life_changes"]
    assert change == {
        "plate": "RIO2A24",
        "baseline": {"years": 6, "equivalent_annual_cost": 39_365.95},
        "simulated": {"years": 4, "equivalent_annual_cost": 52_377.40},
    }
    assert ("RIO2A24", 10_833.65) in plates_and_savings(answer["renewal_candidates"])
    assert "Challenger" in answer["note"]


def test_a_simulation_never_changes_the_official_metrics(renewal_warehouse):  # noqa: F811
    with connect(renewal_warehouse) as con:
        before = list_renewal_candidates(con, 2027)
    simulate_scenario(
        renewal_warehouse, 2027, discount_rate=0.15, km_per_month={"RIO2A24": 2_000}
    )
    with connect(renewal_warehouse) as con:
        after = list_renewal_candidates(con, 2027)
        a = explain_vehicle_cost(con, "RIO2A24")

    assert after == before
    assert a["economic_life"]["years"] == 6


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"discount_rate": 0}, "Discount Rate"),
        ({"fuel_prices": {"hydrogen": 9.0}}, "hydrogen"),
        ({"km_per_month": {"XYZ9Z99": 1_000}}, "XYZ9Z99"),
        ({"km_per_month": {"RIO2A24": -5}}, "km_per_month"),
        ({}, "at least one"),
    ],
)
def test_invalid_scenarios_are_refused(renewal_warehouse, overrides, reason):  # noqa: F811
    with pytest.raises(ValueError, match=reason):
        simulate_scenario(renewal_warehouse, 2027, **overrides)
