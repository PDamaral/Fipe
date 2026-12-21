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
    build_renewal_warehouse,
)

pytest.importorskip("duckdb")
pytest.importorskip("dbt")

TODAY = dt.date(2026, 12, 15)


@pytest.fixture
def renewal_warehouse(tmp_path):
    """Each test that records events gets its own warehouse."""
    return build_renewal_warehouse(tmp_path / "renewal.duckdb")


@pytest.fixture(scope="module")
def preview_only_warehouse(tmp_path_factory):
    """Shared by tests that only preview: a refused preview stores nothing."""
    return build_renewal_warehouse(tmp_path_factory.mktemp("previews") / "renewal.duckdb")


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


def test_a_recorded_maintenance_reaches_the_metrics_on_the_next_build(renewal_warehouse):
    # Worked by hand. A (model year 2024) is in year of life 3 in 2026. Its class expects
    # 12,000 x 0.15 x 1.35^2 / 12 = 273.375 of Corrective Maintenance and
    # 4 x 1.35^2 / 12 = 0.6075 days of Downtime a month. One Corrective Maintenance of 546.75 with 1 day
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


@pytest.mark.parametrize(
    ("event", "reason"),
    [
        (
            {"type": "odometer_reading", "plate": "XYZ9Z99", "date": "2026-12-01",
             "odometer_km": 10_000},
            "No Vehicle with plate XYZ9Z99",
        ),
        (
            {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-20",
             "odometer_km": 10_000},
            "in the future",
        ),
        (
            {"type": "maintenance", "plate": "RIO2A24", "date": "2026-12-01",
             "kind": "corrective", "cost": -10, "downtime_days": 0},
            "cost can't be negative",
        ),
        (
            {"type": "maintenance", "plate": "RIO2A24", "date": "2026-12-01",
             "kind": "cosmetic", "cost": 10, "downtime_days": 0},
            "kind must be preventive or corrective",
        ),
        (
            {"type": "fleet_purchase", "plate": "RIO2A24", "date": "2026-12-01"},
            "Type must be one of",
        ),
        (
            {"type": "refuelling", "plate": "RIO2A24", "date": "2026-12-01", "liters": 40,
             "cost": 260, "odometer_km": 1, "fipe_price": 1},
            "Not part of a refuelling: fipe_price",
        ),
    ],
)
def test_invalid_events_are_refused_with_the_reason(preview_only_warehouse, event, reason):
    with connect_for_writing(preview_only_warehouse) as con:
        preview = preview_operational_event(con, event, today=TODAY)

    assert preview["valid"] is False
    assert "preview_id" not in preview
    assert any(reason in problem for problem in preview["problems"]), preview["problems"]


def test_the_odometer_never_goes_backwards(renewal_warehouse):
    preview_and_record(
        renewal_warehouse,
        {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-05",
         "odometer_km": 32_000},
    )
    with connect_for_writing(renewal_warehouse) as con:
        later_but_lower = preview_operational_event(
            con,
            {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-10",
             "odometer_km": 31_000},
            today=TODAY,
        )

    assert later_but_lower["valid"] is False
    assert "can't go backwards" in later_but_lower["problems"][0]


def test_only_a_previewed_event_is_recorded_and_only_once(renewal_warehouse):
    event = {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-10",
             "odometer_km": 30_000}
    with connect_for_writing(renewal_warehouse) as con:
        assert record_operational_event(con, "made-up-id", today=TODAY) == {
            "recorded": False,
            "reason": "Unknown preview: preview the event first.",
        }
        stale = preview_operational_event(con, event, today=TODAY)
        first = record_operational_event(con, stale["preview_id"], today=TODAY)
        again = record_operational_event(con, stale["preview_id"], today=TODAY)

    assert first["recorded"] is True
    assert again["recorded"] is False
    assert "already recorded" in again["reason"]


def test_an_event_is_validated_again_when_recorded(renewal_warehouse):
    # Previewed while valid; then a higher reading is recorded for an earlier day.
    with connect_for_writing(renewal_warehouse) as con:
        preview = preview_operational_event(
            con,
            {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-10",
             "odometer_km": 30_000},
            today=TODAY,
        )
    preview_and_record(
        renewal_warehouse,
        {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-05",
         "odometer_km": 32_000},
    )
    with connect_for_writing(renewal_warehouse) as con:
        late = record_operational_event(con, preview["preview_id"], today=TODAY)

    assert late["recorded"] is False
    assert "no longer valid" in late["reason"]


def test_a_mistake_is_fixed_by_a_correction_never_by_editing(renewal_warehouse):
    # The Corrective Maintenance was typed as 546.75 with 1 day off the road; it really cost 273.375 (exactly
    # what the class expects that month) with 0.6075 days. After the correction, A's Cost
    # Factors are back to 1.0, while the original stays on record, marked as corrected.
    wrong = preview_and_record(
        renewal_warehouse,
        {"type": "maintenance", "plate": "RIO2A24", "date": "2026-12-03", "kind": "corrective",
         "cost": 546.75, "downtime_days": 1},
    )
    fixed = preview_and_record(
        renewal_warehouse,
        {"type": "maintenance", "plate": "RIO2A24", "date": "2026-12-03", "kind": "corrective",
         "cost": 273.375, "downtime_days": 0.6075, "note": "Typo in the invoice total",
         "corrects_event_id": wrong["event_id"]},
    )
    with connect_for_writing(renewal_warehouse) as con:
        twice = preview_operational_event(
            con,
            {"type": "maintenance", "plate": "RIO2A24", "date": "2026-12-03",
             "kind": "corrective", "cost": 1, "downtime_days": 0,
             "corrects_event_id": wrong["event_id"]},
            today=TODAY,
        )
        other_type = preview_operational_event(
            con,
            {"type": "odometer_reading", "plate": "RIO2A24", "date": "2026-12-03",
             "odometer_km": 1, "corrects_event_id": fixed["event_id"]},
            today=TODAY,
        )

    assert "already corrected" in twice["problems"][0]
    assert "same Vehicle and type" in other_type["problems"][0]

    rebuild(renewal_warehouse)
    with connect(renewal_warehouse) as con:
        events = list_operational_events(con, "RIO2A24")["events"]
        answer = explain_vehicle_cost(con, "RIO2A24")

    assert [(e["event_id"], e["corrected"]) for e in events] == [
        (wrong["event_id"], True),
        (fixed["event_id"], False),
    ]
    assert events[0]["cost"] == 546.75  # never edited
    assert events[1]["corrects_event_id"] == wrong["event_id"]
    assert answer["cost_vs_class"]["corrective_maintenance"] == 1.0
    assert answer["cost_vs_class"]["downtime"] == 1.0
