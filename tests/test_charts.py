"""Seam 1: general analyses come back with a ready-made chart; everything else stays
structured data only (ADR 0006)."""

import io

import pytest

from fleet_intelligence.plan import get_renewal_plan
from fleet_intelligence.tools import (
    compare_with_peers,
    explain_vehicle_cost,
    get_class_cost_breakdown,
    get_equivalent_annual_cost_curve,
    list_renewal_candidates,
)
from fleet_intelligence.warehouse import connect
from tests.test_tools import SNAPSHOT_DATE, renewal_warehouse  # noqa: F401

pytest.importorskip("duckdb")
pytest.importorskip("dbt")
Image = pytest.importorskip("PIL.Image")


def assert_png_chart(chart):
    assert chart["media_type"] == "image/png"
    image = Image.open(io.BytesIO(chart["data"]))
    assert image.format == "PNG"
    assert image.size == (1600, 900)  # 800 x 450 at 2x, crisp on any screen


def test_the_equivalent_annual_cost_curve_comes_with_its_chart(renewal_warehouse):  # noqa: F811
    # Worked by hand: A's EAC for keeping it 1..13 years (FIPE prices it up to age 13),
    # lowest at 6 years: its Economic Life.
    with connect(renewal_warehouse) as con:
        answer = get_equivalent_annual_cost_curve(con, "rio2a24")

    assert answer["plate"] == "RIO2A24"
    assert answer["fipe_snapshot_date"] == SNAPSHOT_DATE
    assert answer["age"] == 2
    assert [p["equivalent_annual_cost"] for p in answer["curve"]] == [
        46_200.00, 43_133.33, 41_176.28, 39_982.52, 39_442.59, 39_365.95, 39_690.93,
        40_496.87, 41_720.63, 43_397.51, 45_596.79, 48_398.90, 51_907.52,
    ]
    assert answer["economic_life"] == {"years": 6, "equivalent_annual_cost": 39_365.95}
    assert_png_chart(answer["chart"])


def test_the_renewal_plan_comes_with_its_capital_chart(renewal_warehouse):  # noqa: F811
    with connect(renewal_warehouse) as con:
        plan = get_renewal_plan(con, 2027, 2028, capital_cap_per_year=130_000)

    assert [y["total_capital"] for y in plan["years"]] == [123_500.0, 36_000.0]
    assert_png_chart(plan["chart"])


def test_cost_components_by_vehicle_class_come_with_their_chart(renewal_warehouse):  # noqa: F811
    # Worked by hand: 19 completed Vehicle-years among the evaluable Light Utilities
    # (A 2, B 1, C 8, D 8). Corrective Maintenance per Vehicle-year averages 3,681.46.
    with connect(renewal_warehouse) as con:
        answer = get_class_cost_breakdown(con)

    (light,) = answer["classes"]
    assert light["vehicle_class"] == "Light Utility"
    assert light["vehicle_years"] == 19
    assert light["components"]["corrective_maintenance"] == 3_681.46
    assert light["total"] == pytest.approx(sum(light["components"].values()), abs=0.05)
    assert_png_chart(answer["chart"])


def test_other_answers_stay_structured_data_only(renewal_warehouse):  # noqa: F811
    with connect(renewal_warehouse) as con:
        answers = [
            explain_vehicle_cost(con, "RIO2A24"),
            list_renewal_candidates(con, 2027),
            compare_with_peers(con, "RIO2A24"),
        ]

    assert all("chart" not in answer for answer in answers)
