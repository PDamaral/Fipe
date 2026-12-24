"""Seam 1: odometer readings keep each Vehicle's mileage current (story 30)."""

import datetime as dt

import pytest

from fleet_intelligence.assumptions import Assumptions
from fleet_intelligence.events import preview_operational_event, record_operational_event
from fleet_intelligence.tools import explain_vehicle_cost
from fleet_intelligence.warehouse import build, connect, connect_for_writing
from tests.test_tools import (
    GOLDEN_CATALOG,
    LEMON_HISTORY,
    RELIABLE_HISTORY,
    RENEWAL_FLEET,
    RENEWAL_IMPLEMENTS,
)

pytest.importorskip("duckdb")
pytest.importorskip("dbt")

TODAY = dt.date(2026, 12, 15)

# A's history reports only its mileage: 1,000 km a month, odometer at each month's end.
A_MILEAGE = [
    {"plate": "RIO2A24", "month": month, "km": 1_000.0, "odometer_km": odometer}
    for month, odometer in (("2026-09", 30_000.0), ("2026-10", 31_000.0), ("2026-11", 32_000.0))
]


def build_with_mileage(path):
    build(
        path,
        Assumptions.from_dict(GOLDEN_CATALOG),
        fleet=RENEWAL_FLEET,
        history=LEMON_HISTORY + RELIABLE_HISTORY + A_MILEAGE,
        implements=RENEWAL_IMPLEMENTS,
    )


def record(path, event):
    with connect_for_writing(path) as con:
        preview = preview_operational_event(con, event, today=TODAY)
        if not preview["valid"]:
            return preview
        return record_operational_event(con, preview["preview_id"], today=TODAY)


def test_an_odometer_reading_brings_the_mileage_up_to_date(writable_renewal_warehouse):
    # Worked by hand. History: 32,000 km at the end of November. Reading on 10 December:
    # 33,500 km, so December so far is 1,500 km. The last 12 months with data
    # (September-December) add up to 1,000 x 3 + 1,500 = 4,500 km. A's costs don't change:
    # its history reports no costs, so its Cost Factors stay 1.0.
    build_with_mileage(writable_renewal_warehouse)
    with connect(writable_renewal_warehouse) as con:
        before = explain_vehicle_cost(con, "RIO2A24")
    assert before["mileage"] == {
        "odometer_km": 32_000.0,
        "read_on": "2026-11-30",
        "km_last_12_months": 3_000.0,
    }

    recorded = record(
        writable_renewal_warehouse,
        {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-10",
         "odometer_km": 33_500},
    )
    assert recorded["recorded"] is True
    build_with_mileage(writable_renewal_warehouse)

    with connect(writable_renewal_warehouse) as con:
        after = explain_vehicle_cost(con, "RIO2A24")
    assert after["mileage"] == {
        "odometer_km": 33_500.0,
        "read_on": "2026-12-10",
        "km_last_12_months": 4_500.0,
    }
    assert after["cost_vs_class"] == before["cost_vs_class"]
    assert after["equivalent_annual_cost"] == before["equivalent_annual_cost"]


def test_the_odometer_cant_go_below_the_history(writable_renewal_warehouse):
    build_with_mileage(writable_renewal_warehouse)

    refused = record(
        writable_renewal_warehouse,
        {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-05",
         "odometer_km": 31_800},
    )

    assert refused["valid"] is False
    assert "32,000 km was already read on or before 2026-12-05" in refused["problems"][0]


def test_a_vehicle_with_no_odometer_data_says_so(renewal_warehouse):
    with connect(renewal_warehouse) as con:
        answer = explain_vehicle_cost(con, "OLD3C18")

    assert answer["mileage"] is None
