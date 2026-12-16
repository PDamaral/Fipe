"""Seam 1: the only tools that write. Preview, confirm, append-only (ADR 0005)."""

import datetime as dt

import pytest

from fleet_intelligence.events import (
    list_operational_events,
    preview_operational_event,
    record_operational_event,
)
from fleet_intelligence.tools import explain_vehicle_cost
from fleet_intelligence.warehouse import build, connect, connect_for_writing
from tests.test_tools import (
    GOLDEN_ASSUMPTIONS,
    LEMON_HISTORY,
    RELIABLE_HISTORY,
    RENEWAL_FLEET,
    RENEWAL_IMPLEMENTS,
    renewal_warehouse,  # noqa: F401  (pytest fixture)
)

pytest.importorskip("duckdb")
pytest.importorskip("dbt")

TODAY = dt.date(2026, 12, 15)


def rebuild(path):
    build(
        path,
        GOLDEN_ASSUMPTIONS,
        fleet=RENEWAL_FLEET,
        history=LEMON_HISTORY + RELIABLE_HISTORY,
        implements=RENEWAL_IMPLEMENTS,
    )


def preview_and_record(path, event):
    with connect_for_writing(path) as con:
        preview = preview_operational_event(con, event, today=TODAY)
        assert preview["valid"], preview["problems"]
        return record_operational_event(con, preview["preview_id"], today=TODAY)


def test_a_recorded_maintenance_reaches_the_metrics_on_the_next_build(renewal_warehouse):  # noqa: F811
    # Worked by hand. A (model year 2024) is in year of life 3 in 2026. Its class expects
    # 12,000 x 0.15 x 1.35^2 / 12 = 273.375 of Corrective Maintenance and
    # 4 x 1.35^2 / 12 = 0.6075 days of Downtime a month. One repair of 546.75 with 1 day
    # off the road in December: Cost Factors 546.75 / 273.375 = 2.0 and 1 / 0.6075 = 1.65.
    # A has no other history, so every other factor stays at 1.0.
    event = {
        "type": "maintenance",
        "plate": "rio2a24",
        "date": "2026-12-03",
        "kind": "corrective",
        "cost": 546.75,
        "downtime_days": 1,
        "note": "Clutch replaced",
    }
    with connect_for_writing(renewal_warehouse) as con:
        preview = preview_operational_event(con, event, today=TODAY)

    assert preview["valid"] is True
    assert preview["problems"] == []
    assert preview["event"] == {
        "type": "maintenance",
        "plate": "RIO2A24",
        "date": "2026-12-03",
        "kind": "corrective",
        "cost": 546.75,
        "downtime_days": 1.0,
        "note": "Clutch replaced",
    }

    with connect_for_writing(renewal_warehouse) as con:
        recorded = record_operational_event(con, preview["preview_id"], today=TODAY)
    assert recorded["recorded"] is True
    assert "next pipeline run" in recorded["message"]

    with connect(renewal_warehouse) as con:
        before = explain_vehicle_cost(con, "RIO2A24")
    assert before["cost_vs_class"]["corrective_maintenance"] == 1.0

    rebuild(renewal_warehouse)
    with connect(renewal_warehouse) as con:
        after = explain_vehicle_cost(con, "RIO2A24")
        history = list_operational_events(con, "RIO2A24")

    assert after["cost_vs_class"] == {
        "fuel": 1.0,
        "preventive_maintenance": 1.0,
        "corrective_maintenance": 2.0,
        "tires": 1.0,
        "downtime": 1.65,
    }
    assert [e["event_id"] for e in history["events"]] == [recorded["event_id"]]
